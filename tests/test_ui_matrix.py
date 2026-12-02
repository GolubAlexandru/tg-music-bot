"""Aplicația pe telefoane de mărimi diferite (Chrome fără fereastră; sărit dacă Chrome nu e instalat).

Varianta completă (8 ecrane × 8 mărimi, cu capturi): `python tools/ui_matrix.py --shots`.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import ui_matrix  # noqa: E402

pytestmark = pytest.mark.skipif(ui_matrix.find_chrome() is None, reason="Chrome nu e instalat")

# cele mai riscante combinații: cel mai mic telefon, telefon culcat, tabletă
CASES = [(screen, vp, False) for screen in ("songs", "profile", "player", "invites")
         for vp in ("iphone-se-1", "landscape", "tablet")]
# și fără Telegram (playerul deschis în Safari cu linkul personal)
CASES += [(screen, vp, True) for screen in ("profile", "player") for vp in ("iphone-se-1", "iphone-14")]


@pytest.mark.parametrize(("screen", "viewport", "safari"), CASES)
def test_screen_fits(tmp_path, screen, viewport, safari):
    page = tmp_path / f"{screen}.html"
    page.write_text(ui_matrix.build_page(ui_matrix.SCREENS[screen], safari), encoding="utf-8")
    res = ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS[viewport], None)
    assert not res.get("error"), res
    assert res["overflow"] == [], f"iese din ecran în dreapta: {res['overflow']}"
    assert res["offscreen"] == [], f"comenzi în afara ecranului: {res['offscreen']}"
    assert res["small"] == [], f"butoane prea mici pentru deget: {res['small']}"


def test_sleep_timer_is_gone():
    html = ui_matrix.INDEX.read_text(encoding="utf-8")
    assert "npSleep" not in html and "sleepTimer" not in html and "sleep_" not in html


def _probe(tmp_path, action, probe, safari=False, tg_extra="", auto_browser=False):
    page = tmp_path / "probe.html"
    kw = {"auto_browser": True} if auto_browser else {}
    page.write_text(ui_matrix.build_page(action, safari, tg_extra, probe, **kw), encoding="utf-8")
    res = ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)
    assert "value" in res, res
    return res["value"]


# Sunetul pornește/continuă fără ca pagina să primească evenimentul (Android, aplicația în fundal):
# la revenire, playerul trebuie să arate „cântă”, nu „oprit”.
_SILENT_PLAY = """
  Object.defineProperty(HTMLMediaElement.prototype, "paused", { configurable: true,
    get() { return this.__fakePaused !== false; } });
  const s = window.__songs[0]; play(s, window.__songs, "Test");
  setTimeout(() => {
    for (const el of document.querySelectorAll("audio")) el.dispatchEvent(new Event("pause"));
    document.getElementById("audio").__fakePaused = false;      // cântă, dar fără eveniment „play”
    openNp();
    Object.defineProperty(document, "hidden", { configurable: true, get: () => false });
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
    document.dispatchEvent(new Event("visibilitychange"));
  }, 300);
"""


def test_returning_to_app_shows_playing_state(tmp_path):
    shown = _probe(tmp_path, _SILENT_PLAY,
                   'return document.getElementById("np").classList.contains("paused") ? "paused" : "playing";')
    assert shown == "playing"


# Butonul „Deschide în Safari” are sens doar pe iPhone / iPad (pe Android Telegram cântă și în fundal)
_WEB_BOX = 'showTab("profile");'
_WEB_VISIBLE = 'return !document.getElementById("webBox").hidden && !document.getElementById("webTitle").hidden;'


def test_browser_section_shown_on_android_too(tmp_path):
    # cerință nouă (2026-12-01): toți utilizatorii sunt trimiși în browser, deci și pe Android
    assert _probe(tmp_path, _WEB_BOX, _WEB_VISIBLE, tg_extra='platform: "android"') is True


def test_safari_button_shown_on_iphone(tmp_path):
    assert _probe(tmp_path, _WEB_BOX, _WEB_VISIBLE, tg_extra='platform: "ios"') is True


def test_web_box_shown_inside_safari(tmp_path):
    assert _probe(tmp_path, _WEB_BOX, 'return !document.getElementById("webBox").hidden;', safari=True) is True


def test_returning_to_app_follows_next_song_started_in_background(tmp_path):
    action = """
  Object.defineProperty(HTMLMediaElement.prototype, "paused", { configurable: true,
    get() { return this.__fakePaused !== false; } });
  window.__songs[1].src = "data:audio/mpeg,2";
  const s = window.__songs[0]; play(s, window.__songs, "Test");
  setTimeout(() => {
    const a2 = document.getElementById("audio2");
    a2.setAttribute("src", "data:audio/mpeg,2");
    a2.__fakePaused = false;                                   // piesa următoare cântă pe celălalt element
    document.dispatchEvent(new Event("visibilitychange"));
  }, 300);
"""
    title = _probe(tmp_path, action,
                   'return [document.getElementById("npTitle").textContent, document.getElementById("np").classList.contains("paused")];')
    assert title == ["Nightcall (Extended Version With A Very Long Title) 2", False]


def test_minimize_and_return_several_times(tmp_path):
    """Flux complet: ieși din aplicație / revii de mai multe ori; între timp sunetul se oprește, repornește
    și trece singur la piesele următoare (pe ambele elemente <audio>), fără ca pagina să primească evenimente."""
    action = """
  Object.defineProperty(HTMLMediaElement.prototype, "paused", { configurable: true,
    get() { return this.__fakePaused !== false; } });
  let hidden = false;
  Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => hidden ? "hidden" : "visible" });
  const flip = (h) => { hidden = h; document.dispatchEvent(new Event("visibilitychange")); };
  for (let i = 0; i < 4; i++) window.__songs[i].src = "data:audio/mpeg," + i;
  const A = document.getElementById("audio"), B = document.getElementById("audio2");
  const shown = () => [document.getElementById("npTitle").textContent.slice(-1),
                       document.getElementById("np").classList.contains("paused") ? "paused" : "playing"];
  window.__res = [];
  play(window.__songs[0], window.__songs, "Test");
  A.__fakePaused = false;
  openNp();
  const cycles = [
    () => { A.__fakePaused = true; },                                              // s-a oprit (căști scoase)
    () => { A.__fakePaused = false; },                                             // repornit din notificare
    () => { A.__fakePaused = true; B.setAttribute("src", "data:audio/mpeg,1"); B.__fakePaused = false; },  // piesa 2
    () => { B.__fakePaused = true; A.setAttribute("src", "data:audio/mpeg,2"); A.__fakePaused = false; },  // piesa 3
  ];
  let k = 0;
  const next = () => {
    if (k >= cycles.length) return;
    flip(true);
    cycles[k++]();
    setTimeout(() => { flip(false); window.__res.push(shown()); setTimeout(next, 150); }, 150);
  };
  setTimeout(next, 300);
"""
    res = _probe(tmp_path, action, "return window.__res;")
    assert res == [["1", "paused"], ["1", "playing"], ["2", "playing"], ["3", "playing"]]


# ---------------------------------------------------------------- sincronizare între ferestre
# Pe Android fiecare intrare în aplicație deschide o fereastră nouă, iar cea veche cântă mai departe în fundal.

_OTHER_PLAYING = """
  setTimeout(() => {
    window.__sse("player", { iid: "otherwin01", playing: true, pos: 40, dur: 388, started: Date.now() - 40000,
      song: { id: 342, title: "Army", artist: "Ellie Goulding", thumb: null } });
    setTimeout(() => {
      window.__shown = [document.getElementById("npTitle").textContent,
                        document.getElementById("np").classList.contains("paused") ? "paused" : "playing",
                        document.getElementById("mini").classList.contains("show")];
      window.__calls.length = 0;
      document.getElementById("npPlay").click();
      document.getElementById("npNext").click();
    }, 200);
  }, 300);
"""


def test_new_window_shows_song_playing_in_other_window_and_controls_it(tmp_path):
    res = _probe(tmp_path, _OTHER_PLAYING, """
      const cmds = window.__calls.filter((c) => c.path.startsWith("api/player/cmd")).map((c) => [c.body.to, c.body.cmd]);
      return [window.__shown, cmds];""")
    assert res == [["Army", "playing", True], [["otherwin01", "pause"], ["otherwin01", "next"]]]


def test_window_stops_when_another_window_starts_playing(tmp_path):
    action = """
  Object.defineProperty(HTMLMediaElement.prototype, "paused", { configurable: true,
    get() { return this.__fakePaused !== false; } });
  HTMLMediaElement.prototype.pause = function () { this.__fakePaused = true; this.dispatchEvent(new Event("pause")); };
  window.__songs[0].src = "data:audio/mpeg,0";
  play(window.__songs[0], window.__songs, "Test");
  document.getElementById("audio").__fakePaused = false;
  document.getElementById("audio").dispatchEvent(new Event("play"));
  setTimeout(() => {
    window.__sse("player", { iid: "otherwin02", playing: true, pos: 1, dur: 200, started: Date.now() + 5,
      song: { id: 375, title: "Alta", artist: "X", thumb: null } });
  }, 300);
"""
    res = _probe(tmp_path, action, 'return document.getElementById("audio").paused;')
    assert res is True


def test_events_connect_in_browser_mode_too(tmp_path):
    url = _probe(tmp_path, "", "return window.__esUrl || null;", safari=True)
    assert url and url.startswith("api/events?wt=")


# Prin tunelul Cloudflare gratuit conexiunea live (SSE) nu livrează nimic (răspunsul stă în buffer):
# fereastra nouă trebuie să afle ce cântă cealaltă prin cereri obișnuite (GET api/player).
def test_new_window_learns_other_window_without_live_events(tmp_path):
    action = """
  FAKE["api/player"] = { others: [{ iid: "otherwin03", playing: true, pos: 61, dur: 388, started: 1,
    song: { id: 342, title: "Army", artist: "Ellie Goulding", thumb: null } }],
    cmds: [{ id: 7, to: "x", cmd: "pause" }] };
  document.dispatchEvent(new Event("visibilitychange"));      // utilizatorul revine în aplicație
"""
    res = _probe(tmp_path, action, """
      return [document.getElementById("npTitle").textContent,
              document.getElementById("np").classList.contains("paused") ? "paused" : "playing",
              window.__calls.some((c) => c.path.startsWith("api/player?iid="))];""")
    assert res == ["Army", "playing", True]



# ---------------------------------------------------------------- deschiderea automată în browser
_GB = 'return [!document.getElementById("goBrowser").hidden, window.__opened || null, window.__closed || false];'


def test_opening_from_telegram_sends_user_to_browser(tmp_path):
    shown, opened, _ = _probe(tmp_path, "", _GB, tg_extra='platform: "android", close(){ window.__closed = true; }',
                              auto_browser=True)
    assert shown is True
    url, opts = opened
    assert url.endswith("#t=" + "T" * 43) and opts == {"try_browser": "chrome"}


def test_iphone_asks_for_safari(tmp_path):
    _, (url, opts), _ = _probe(tmp_path, "", _GB, tg_extra='platform: "ios"', auto_browser=True)
    assert opts == {"try_browser": "safari"}


def test_telegram_window_closes_once_browser_is_open(tmp_path):
    action = """
  Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
  document.dispatchEvent(new Event("visibilitychange"));       // browserul a acoperit Telegram
"""
    _, _, closed = _probe(tmp_path, action, _GB, tg_extra='platform: "android", close(){ window.__closed = true; }',
                          auto_browser=True)
    assert closed is True


def test_stay_in_telegram_loads_library_and_is_remembered(tmp_path):
    action = 'setTimeout(() => document.getElementById("gbStay").click(), 100);'
    res = _probe(tmp_path, action, """return [!document.getElementById("goBrowser").hidden,
        document.querySelectorAll("#list li").length > 0, localStorage.getItem("autoBrowser")];""",
                 tg_extra='platform: "android"', auto_browser=True)
    assert res == [False, True, "0"]


def test_no_redirect_inside_browser(tmp_path):
    assert _probe(tmp_path, "", 'return !document.getElementById("goBrowser") || document.getElementById("goBrowser").hidden;',
                  safari=True) is True


# ---------------------------------------------------------------- iPhone: „Pune pe ecranul principal”
_IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
_SHEET = 'const t = document.querySelector("#sheetRoot .s-title"); return t ? t.textContent : null;'


def _a2hs(tmp_path, action="", ua=_IPHONE_UA, safari=True):
    page = tmp_path / "a2hs.html"
    page.write_text(ui_matrix.build_page(action, safari, "", _SHEET, ua=ua), encoding="utf-8")
    res = ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)
    return res["value"]


def test_iphone_safari_asks_to_add_to_home_screen(tmp_path):
    assert _a2hs(tmp_path) == "Pune playerul pe ecranul principal"


def test_no_home_screen_question_when_already_added_or_not_iphone(tmp_path):
    assert _a2hs(tmp_path, ua="Mozilla/5.0 (Linux; Android 14) Chrome/131.0 Mobile Safari/537.36") is None
    # deja pe ecranul principal (aplicația pornită de pe iconiță)
    page = tmp_path / "s.html"
    html = ui_matrix.build_page("", True, "", _SHEET, ua=_IPHONE_UA).replace(
        "<script>", '<script>Object.defineProperty(navigator, "standalone", { get: () => true });', 1)
    page.write_text(html, encoding="utf-8")
    assert ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)["value"] is None


def test_home_screen_question_not_repeated_after_done(tmp_path):
    page = tmp_path / "d.html"
    html = ui_matrix.build_page("", True, "", _SHEET, ua=_IPHONE_UA).replace(
        "<script>", '<script>localStorage.setItem("a2hs", "done");', 1)
    page.write_text(html, encoding="utf-8")
    assert ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)["value"] is None


# ---------------------------------------------------------------- copierea linkului personal (Android)
def test_copy_link_shows_copy_button_and_steps_for_chrome(tmp_path):
    action = """
  showTab("profile");
  setTimeout(() => document.getElementById("webCopy").click(), 200);
  setTimeout(() => { const b = document.getElementById("linkCopyBtn"); if (b) b.click(); }, 900);
"""
    res = _probe(tmp_path, action, """
      const s = document.querySelector("#sheetRoot .sheet");
      return s ? [!!document.getElementById("linkCopyBtn"), s.textContent.includes("Chrome"),
                  !s.textContent.includes("Safari"), (document.querySelector(".web-link") || {}).value || ""] : null;""",
                 tg_extra='platform: "android"')
    assert res is not None
    has_btn, mentions_chrome, no_safari, link = res
    assert has_btn and mentions_chrome and no_safari and link.endswith("#t=" + "T" * 43)


def test_redirect_screen_explains_what_to_do_if_browser_did_not_open(tmp_path):
    res = _probe(tmp_path, "", """const g = document.getElementById("goBrowser");
      return [g.textContent.includes("Chrome"), !!document.getElementById("gbCopy")];""",
                 tg_extra='platform: "android"', auto_browser=True)
    assert res == [True, True]


# ---------------------------------------------------------------- buton „Pune pe ecranul principal” în Profil
_INAPP_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"  # WebView, nu Safari


def _profile_install(tmp_path, ua, extra=""):
    page = tmp_path / "pi.html"
    action = ('localStorage.setItem("a2hs", "done"); showTab("profile");' + extra +
              'setTimeout(() => { const b = document.getElementById("webInstall"); window.__vis = !!b && !b.hidden;'
              ' if (window.__vis) b.click(); }, 300);')
    page.write_text(ui_matrix.build_page(action, True, "", """
      const t = document.querySelector("#sheetRoot .sheet");
      return [window.__vis, t ? t.textContent : null, window.__prompted || false];""", ua=ua), encoding="utf-8")
    return ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)["value"]


def test_profile_button_shows_home_screen_steps_on_iphone_even_after_dismiss(tmp_path):
    vis, sheet, _ = _profile_install(tmp_path, _IPHONE_UA)
    assert vis is True and "Pune playerul pe ecranul principal" in sheet and "Partajează" in sheet


def test_in_app_browser_on_iphone_first_says_open_in_safari(tmp_path):
    vis, sheet, _ = _profile_install(tmp_path, _INAPP_UA)
    assert vis is True and "Deschide pagina în Safari" in sheet


def test_android_profile_button_uses_chrome_install_prompt(tmp_path):
    ua = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36"
    extra = ('const ev = new Event("beforeinstallprompt"); ev.prompt = () => { window.__prompted = true; };'
             ' ev.userChoice = Promise.resolve({ outcome: "accepted" }); window.dispatchEvent(ev);')
    vis, _, prompted = _profile_install(tmp_path, ua, extra)
    assert vis is True and prompted is True


def test_android_profile_button_hidden_without_install_prompt(tmp_path):
    ua = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36"
    vis, _, _ = _profile_install(tmp_path, ua)
    assert vis is False


# ---------------------------------------------------------------- butoanele de pe ecranul de blocare
# iOS pune ⟲10/⟳10 în locul lui ⏮/⏭ dacă pagina înregistrează seekbackward/seekforward → pe iPhone
# piesa nu se mai poate schimba din afara playerului (ecran blocat, Centrul de control).
_MS_SPY = ('<script>window.__ms = {}; window.__msCalls = []; MediaSession.prototype.setActionHandler = function (a, f) '
           '{ window.__ms[a] = typeof f === "function"; window.__msCalls.push([a, typeof f === "function"]); };</script>')


def _media_actions(tmp_path, ua, safari=True):
    page = tmp_path / "ms.html"
    html = ui_matrix.build_page("", safari, "", "return window.__ms;", ua=ua).replace("<head>", "<head>" + _MS_SPY, 1)
    page.write_text(html, encoding="utf-8")
    return ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)["value"]


def test_iphone_lock_screen_gets_next_and_previous_not_skip_10s(tmp_path):
    ms = _media_actions(tmp_path, _IPHONE_UA)
    assert ms.get("nexttrack") is True and ms.get("previoustrack") is True
    assert not ms.get("seekforward") and not ms.get("seekbackward")
    assert ms.get("seekto") is True                     # derularea pe bara de progres rămâne


def test_android_keeps_all_lock_screen_actions(tmp_path):
    ms = _media_actions(tmp_path, "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36")
    assert ms.get("nexttrack") and ms.get("previoustrack") and ms.get("seekforward")



def test_iphone_explicitly_removes_skip_10s_and_reasserts_tracks_on_each_song(tmp_path):
    """Safari pune singur ⟲10/⟳10 dacă nu sunt scoase explicit; la o piesă nouă iOS poate reseta acțiunile."""
    page = tmp_path / "ms2.html"
    action = ('window.__songs[0].src = "data:audio/mpeg,0"; window.__msCalls.length = 0;'
              'play(window.__songs[0], window.__songs, "Test");')
    html = ui_matrix.build_page(action, True, "", "return window.__msCalls;", ua=_IPHONE_UA).replace(
        "<head>", "<head>" + _MS_SPY, 1)
    page.write_text(html, encoding="utf-8")
    calls = ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)["value"]
    assert ["seekforward", False] in calls and ["seekbackward", False] in calls     # scoase explicit (null)
    assert ["nexttrack", True] in calls and ["previoustrack", True] in calls       # reconfirmate la piesa nouă


def test_profile_shows_the_page_version(tmp_path):
    v = _probe(tmp_path, 'showTab("profile");',
               'const e = document.getElementById("pVersion"); return e ? e.textContent : null;', safari=True)
    assert v and v.startswith("v")


# ---------------------------------------------------------------- versiune nouă pe server
_NEW_VERSION_HEAD = """
  const realFetch = window.fetch;
  window.fetch = (path, opts) => (opts && opts.method === "HEAD")
    ? Promise.resolve({ ok: true, headers: { get: (h) => h.toLowerCase() === "etag" ? '"newversion0000"' : null } })
    : realFetch(path, opts);
"""


def _with_version(tmp_path, action, probe, safari=True):
    page = tmp_path / "upd.html"
    html = ui_matrix.build_page(action, safari, "", probe).replace("__PAGE_VERSION__", "oldversion0000")
    page.write_text(html, encoding="utf-8")
    return ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS["iphone-14"], None)["value"]


def test_old_app_is_told_to_update_from_profile(tmp_path):
    action = _NEW_VERSION_HEAD + """
  play(window.__songs[0], window.__songs, "Test");               // o piesă în player → nu reîncarcă singură
  // sursa falsă dă o eroare de redare (alt toast) → citim mesajul imediat după revenire
  setTimeout(() => { document.dispatchEvent(new Event("visibilitychange")); }, 300);
  setTimeout(() => { window.__t = document.getElementById("toast").textContent; showTab("profile"); }, 450);
"""
    res = _with_version(tmp_path, action, """
      const tab = document.querySelector('nav#tabs button[data-tab="profile"]');
      const b = document.getElementById("appUpdate");
      return [tab.classList.contains("has-update"), !!b && !b.hidden, b ? b.textContent : null,
              window.__t];""")
    badge, visible, label, toast = res
    assert badge is True and visible is True
    assert "Actualizează" in label
    assert "versiune nouă" in toast and "Profil" in toast


def test_update_button_when_already_latest_says_so(tmp_path):
    action = """
  window.fetch = ((realFetch) => (path, opts) => (opts && opts.method === "HEAD")
    ? Promise.resolve({ ok: true, headers: { get: () => '"oldversion0000"' } }) : realFetch(path, opts))(window.fetch);
  showTab("profile");
  setTimeout(() => document.getElementById("appUpdate").click(), 300);
"""
    toast = _with_version(tmp_path, action, 'return document.getElementById("toast").textContent;')
    assert "ultima versiune" in toast


# ---------------------------------------------------------------- PC (ecran lat): meniu lateral, bara playerului, tastatură
CASES_DESKTOP = [(screen, vp) for screen in ("songs", "playlists", "profile", "player", "queue", "mini")
                 for vp in ("small-laptop", "laptop", "desktop")]


@pytest.mark.parametrize(("screen", "viewport"), CASES_DESKTOP)
def test_desktop_screen_fits(tmp_path, screen, viewport):
    page = tmp_path / f"{screen}.html"
    page.write_text(ui_matrix.build_page(ui_matrix.SCREENS[screen]), encoding="utf-8")
    res = ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS[viewport], None)
    assert not res.get("error"), res
    assert res["overflow"] == [] and res["offscreen"] == [] and res["small"] == [], res


def _at(tmp_path, action, probe, viewport, safari=False, tg_extra=""):
    page = tmp_path / "probe.html"
    page.write_text(ui_matrix.build_page(action, safari, tg_extra, probe), encoding="utf-8")
    res = ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS[viewport], None)
    assert "value" in res, res
    return res["value"]


_NAV = """const r = document.getElementById("tabs").getBoundingClientRect();
          return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height), innerHeight];"""


def test_sidebar_on_pc_bottom_bar_on_phone(tmp_path):
    left, top, width, height, h = _at(tmp_path, "", _NAV, "laptop")
    assert left == 0 and top == 0 and 200 <= width <= 260 and height == h       # meniu în stânga, pe toată înălțimea
    left, top, width, height, h = _at(tmp_path, "", _NAV, "iphone-14")
    assert width == 390 and top + height == h and height < 120                   # bara de jos, ca înainte


_HEADER_OPAQUE = """const cs = getComputedStyle(document.querySelector("#vSongs header"));
  const m = cs.backgroundColor.match(/rgba?\\(([^)]+)\\)/); const parts = m ? m[1].split(",") : [];
  return [cs.backgroundImage, parts.length < 4 || parseFloat(parts[3]) === 1];"""


@pytest.mark.parametrize("viewport", ["iphone-14", "laptop"])
def test_chips_area_is_opaque_so_list_does_not_show_through(tmp_path, viewport):
    image, opaque = _at(tmp_path, "scrollTo(0, 300);", _HEADER_OPAQUE, viewport)
    assert image == "none" and opaque is True


_COLS = """const a = document.getElementById("topBox").getBoundingClientRect();
  const b = document.querySelector(".col-main").getBoundingClientRect();
  return [Math.round(a.left), Math.round(b.left), Math.round(a.top), Math.round(b.top)];"""


def test_most_played_and_recent_side_by_side_on_pc(tmp_path):
    a_left, b_left, a_top, b_top = _at(tmp_path, "", _COLS, "desktop")
    assert b_left > a_left + 300 and abs(a_top - b_top) < 20
    a_left, b_left, a_top, b_top = _at(tmp_path, "", _COLS, "iphone-14")
    assert a_left == b_left and b_top > a_top                                     # pe telefon: una sub alta


_BAR = """const r = document.getElementById("mini").getBoundingClientRect();
  const vis = (id) => { const e = document.getElementById(id); const q = e.getBoundingClientRect();
                        return q.width > 0 && q.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
  return [Math.round(r.left), Math.round(r.right), Math.round(r.bottom), innerWidth, innerHeight,
          ["dPrev", "dPlay", "dNext", "dSeek", "dVol", "dLike"].map(vis)];"""


def test_pc_player_bar_spans_from_sidebar_to_right_edge(tmp_path):
    left, right, bottom, w, h, vis = _at(tmp_path, ui_matrix.SCREENS["mini"], _BAR, "laptop")
    assert 200 <= left <= 260 and right == w and bottom == h and all(vis)
    left, right, bottom, w, h, vis = _at(tmp_path, ui_matrix.SCREENS["mini"], _BAR, "iphone-14")
    assert not any(vis)                                                          # telefon: playerul mic de azi


_KEYS = ui_matrix.SCREENS["mini"] + """
  window.__toggles = 0; const real = togglePlay; togglePlay = () => { window.__toggles++; };
  setTimeout(() => {
    const key = (el, type, k) => { const e = new KeyboardEvent(type, { key: k, code: k === " " ? "Space" : k,
                                                                      bubbles: true, cancelable: true });
                                   el.dispatchEvent(e); return e.defaultPrevented; };
    window.__space = key(document.body, "keydown", " ");                 // Spațiu → ⏯
    key(document.getElementById("search"), "keydown", " ");              // scrii în căutare → nimic
    const next = document.getElementById("dNext"); next.focus();
    key(next, "keydown", " "); window.__up = key(next, "keyup", " ");    // butonul selectat nu e „apăsat” din nou
    key(document.body, "keydown", "/");
  }, 300);
"""


def test_keyboard_space_toggles_and_slash_focuses_search(tmp_path):
    toggles, space_prevented, keyup_prevented, active = _at(tmp_path, _KEYS, """
      return [window.__toggles, window.__space, window.__up, document.activeElement.id];""", "laptop")
    assert toggles == 2                       # o dată pe pagină, o dată pe butonul ⏭ selectat; în căutare nu
    assert space_prevented is True and keyup_prevented is True
    assert active == "search"


def test_full_player_two_columns_on_pc(tmp_path):
    probe = """const c = document.getElementById("npCover").getBoundingClientRect();
      const t = document.querySelector("#np .np-title").getBoundingClientRect();
      return [Math.round(c.right), Math.round(t.left), Math.round(c.top), Math.round(t.top)];"""
    cover_right, title_left, cover_top, title_top = _at(tmp_path, ui_matrix.SCREENS["player"], probe, "desktop")
    assert cover_right < title_left
    cover_right, title_left, cover_top, title_top = _at(tmp_path, ui_matrix.SCREENS["player"], probe, "iphone-14")
    assert title_top > cover_top + 100                                          # telefon: titlul sub copertă


def test_pc_bar_follows_song_playing_in_other_window(tmp_path):
    action = ui_matrix.SCREENS["mini"] + """
  setTimeout(() => { remote = { iid: "x", song: current, playing: false, pos: 50, dur: 200, at: Date.now() };
                     paintRemoteTime(); }, 300);"""
    cur, dur, seek = _at(tmp_path, action, """return [document.getElementById("dCur").textContent,
        document.getElementById("dDur").textContent, document.getElementById("dSeek").value];""", "laptop")
    assert cur == "0:50" and dur == "3:20" and seek == "250"


def test_sidebar_not_covered_by_telegram_top_bar(tmp_path):
    action = 'document.documentElement.style.setProperty("--tg-safe-area-inset-top", "48px");'
    top = _at(tmp_path, action, 'return Math.round(document.querySelector("nav#tabs .brand").getBoundingClientRect().top);',
              "desktop")
    assert top >= 48


_QUEUE = ui_matrix.SCREENS["queue"]
_SHEET_POS = """const r = document.querySelector(".sheet").getBoundingClientRect();
  return [Math.round(r.top), Math.round(r.bottom), Math.round(r.left + r.width / 2), innerWidth, innerHeight];"""


def test_sheet_is_centred_dialog_on_pc_and_bottom_drawer_on_phone(tmp_path):
    top, bottom, cx, w, h = _at(tmp_path, _QUEUE, _SHEET_POS, "laptop")
    assert top > 0 and bottom < h and abs(cx - w / 2) <= 2
    top, bottom, cx, w, h = _at(tmp_path, _QUEUE, _SHEET_POS, "iphone-14")
    assert bottom == h
