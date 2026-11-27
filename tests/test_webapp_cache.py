"""webapp.MusicWebApp: lock-urile per piesă se șterg după folosire."""

import asyncio

import webapp


def test_ensure_cached_drops_lock_after_use(monkeypatch):
    app = webapp.MusicWebApp(None, None, None, None, None, None, None)

    async def fake_cache(row):
        await asyncio.sleep(0.01)
        return f"path-{row['id']}"

    monkeypatch.setattr(app, "_cache_file", fake_cache)

    async def scenario():
        results = await asyncio.gather(*(app._ensure_cached({"id": i % 3}) for i in range(9)))
        return results

    results = asyncio.run(scenario())
    assert results == [f"path-{i % 3}" for i in range(9)]
    assert app._locks == {} and app._lock_users == {}
