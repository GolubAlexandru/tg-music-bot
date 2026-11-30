"""Sincronizarea playerului între ferestrele aceluiași utilizator (player_sync + /api/player + SSE)."""

import asyncio
import json

import pytest

import player_sync
from tests.test_web_sessions import ADMIN, MEMBER, _init_data, _run, rdb  # noqa: F401  (fixture refolosit)


@pytest.fixture(autouse=True)
def _clean():
    player_sync.reset()
    yield
    player_sync.reset()


async def _read_events(resp, n, timeout=3.0):
    """Primele `n` evenimente SSE (nume, date) de pe o conexiune deschisă."""
    out, name = [], None
    async def loop():
        nonlocal name
        while len(out) < n:
            line = (await resp.content.readline()).decode().rstrip("\n")
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: ") and name:
                out.append((name, json.loads(line[6:])))
                name = None
    await asyncio.wait_for(loop(), timeout)
    return out


SONG = {"id": 342, "title": "Army", "artist": "Ellie Goulding", "thumb": None}


def test_new_window_gets_state_of_playing_window_and_commands_reach_it(rdb):  # noqa: F811
    async def scenario(http, base):
        tg = {"X-Init-Data": _init_data(MEMBER)}
        # fereastra A (cântă) e conectată
        a = await http.get(base + "/api/events", params={"init": tg["X-Init-Data"], "iid": "windowAAA1"})
        async with http.post(base + "/api/player", headers=tg, json={
                "iid": "windowAAA1", "song": SONG, "playing": True, "pos": 12.5, "dur": 388, "started": 1000}) as r:
            assert r.status == 200
        # fereastra B se deschide: primește imediat starea lui A
        b = await http.get(base + "/api/events", params={"init": tg["X-Init-Data"], "iid": "windowBBB2"})
        (name, state), = await _read_events(b, 1)
        assert name == "player" and state["iid"] == "windowAAA1" and state["playing"] is True
        assert state["song"]["title"] == "Army" and state["pos"] == 12.5
        # B îi cere lui A pauză → A primește comanda
        async with http.post(base + "/api/player/cmd", headers=tg, json={"to": "windowAAA1", "cmd": "pause"}) as r:
            assert r.status == 200
        got = await _read_events(a, 2)              # propria stare + comanda
        assert ("player_cmd", "windowAAA1", "pause") in [(n, d.get("to"), d.get("cmd")) for n, d in got]
        # A se închide (pagehide anunță „fără piesă”) → B iese din modul „altă fereastră”
        async with http.post(base + "/api/player", headers=tg, json={"iid": "windowAAA1", "song": None}) as r:
            assert r.status == 200
        got_b = await _read_events(b, 2)            # comanda (o ignoră clientul: nu e pentru el) + A fără piesă
        assert got_b[0][0] == "player_cmd"
        assert got_b[1][0] == "player" and got_b[1][1]["iid"] == "windowAAA1" and got_b[1][1]["song"] is None
        a.close()
        b.close()
        return True

    assert _run(rdb, scenario)


def test_state_is_per_user(rdb):  # noqa: F811
    player_sync.update(MEMBER, "windowAAA1", {"song": SONG, "playing": True})
    assert player_sync.others(ADMIN, "x" * 10) == []
    assert [s["iid"] for s in player_sync.others(MEMBER, "windowBBB2")] == ["windowAAA1"]
    assert player_sync.others(MEMBER, "windowAAA1") == []      # nu-și vede propria stare


def test_input_is_validated(rdb):  # noqa: F811
    async def scenario(http, base):
        tg = {"X-Init-Data": _init_data(MEMBER)}
        out = []
        for path, body in (("/api/player", {"iid": "bad id!", "song": SONG}),
                           ("/api/player", {"song": SONG}),
                           ("/api/player/cmd", {"to": "windowAAA1", "cmd": "rm -rf"}),
                           ("/api/player/cmd", {"to": "../x", "cmd": "pause"})):
            async with http.post(base + path, headers=tg, json=body) as r:
                out.append(r.status)
        async with http.post(base + "/api/player", json={"iid": "windowAAA1"}) as r:
            out.append(r.status)
        return out

    assert _run(rdb, scenario) == [400, 400, 400, 400, 401]


def test_song_fields_are_trimmed_and_no_song_means_not_playing():
    st = player_sync.update(MEMBER, "windowAAA1", {"song": {"id": 1, "title": "x" * 999, "evil": "<script>"},
                                                   "playing": True, "pos": -5, "dur": "a"})
    assert len(st["song"]["title"]) == 300 and "evil" not in st["song"]
    assert st["pos"] == 0.0 and st["dur"] is None
    st = player_sync.update(MEMBER, "windowAAA1", {"song": None, "playing": True})
    assert st["playing"] is False


def test_poll_returns_other_windows_and_commands_once(rdb):  # noqa: F811
    async def scenario(http, base):
        tg = {"X-Init-Data": _init_data(MEMBER)}
        await http.post(base + "/api/player", headers=tg, json={"iid": "windowAAA1", "song": SONG, "playing": True})
        async with http.get(base + "/api/player", headers=tg, params={"iid": "windowBBB2"}) as r:
            b = await r.json()
        await http.post(base + "/api/player/cmd", headers=tg, json={"to": "windowAAA1", "cmd": "next"})
        async with http.get(base + "/api/player", headers=tg, params={"iid": "windowAAA1"}) as r:
            a1 = await r.json()
        async with http.get(base + "/api/player", headers=tg, params={"iid": "windowAAA1"}) as r:
            a2 = await r.json()
        async with http.get(base + "/api/player", headers=tg, params={"iid": "bad!"}) as r:
            bad = r.status
        return b, a1, a2, bad

    b, a1, a2, bad = _run(rdb, scenario)
    assert [s["iid"] for s in b["others"]] == ["windowAAA1"] and b["cmds"] == []
    assert a1["others"] == [] and [(c["to"], c["cmd"]) for c in a1["cmds"]] == [("windowAAA1", "next")]
    assert a2["cmds"] == []                      # o comandă se livrează o singură dată
    assert bad == 400
