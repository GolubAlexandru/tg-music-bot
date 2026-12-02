"""Verifică aplicația (webapp/index.html) pe mai multe telefoane, cu Chrome fără fereastră.

Pentru fiecare ecran × dimensiune: pagina primește un Telegram fals și un API fals (fără server, fără
rețea), deschide ecranul, apoi măsoară în pagină:
  - overflow orizontal (ceva iese din ecran în dreapta, fără să fie într-un container care derulează);
  - butonul play / bara de jos vizibile în ecran;
  - butoane prea mici pentru deget (< MIN_TAP px; pictogramele au 44 px, butoanele cu text minimum 40 px).
Rezultatul e JSON; capturile (opțional) rămân în folderul dat, pentru ochi.

  python tools/ui_matrix.py [--out DIR] [--screens songs,player] [--shots]
Iese cu 1 dacă găsește probleme. Necesită Google Chrome / Chromium instalat.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "webapp" / "index.html"
MIN_TAP = 40

VIEWPORTS = {
    "iphone-se-1": (320, 568),
    "android-small": (360, 740),
    "iphone-se-2": (375, 667),
    "iphone-14": (390, 844),
    "iphone-11": (414, 896),
    "iphone-pro-max": (430, 932),
    "landscape": (844, 390),
    "tablet": (768, 1024),
    "small-laptop": (1024, 768),
    "laptop": (1366, 768),
    "desktop": (1920, 1080),
}

_SONG = {"id": 1, "title": "Nightcall (Extended Version With A Very Long Title)", "artist": "Kavinsky feat. Lovefoxxx",
         "added": "2026-11-01 10:00:00", "thumb": None, "src": "", "can_delete": True, "liked": False, "plays": 9,
         "color": None, "period_plays": 9}
_SONGS = [dict(_SONG, id=i, title=f"{_SONG['title']} {i}") for i in range(1, 13)]
_STATS = {"period": "month", "year": 2026, "month": 11, "has_prev": True, "has_next": False,
          "summary": {"plays": 1284, "minutes": 4310, "unknown_duration_plays": 2, "songs": 470, "artists": 210},
          "top_songs": _SONGS[:5],
          "top_artists": [{"artist": f"Artist cu nume foarte lung {i}", "plays": 20 - i} for i in range(5)],
          "activity": [{"key": f"2026-11-{d:02d}", "plays": (d * 7) % 11} for d in range(1, 31)]}
_INVITES = {"invites": [
    {"code": "a", "link": "", "created_at": "2026-11-28 10:00:00", "expires_at": "2026-12-05 10:00:00",
     "status": "active", "used_name": None, "used_access": None},
    {"code": "b", "link": "", "created_at": "2026-11-20 10:00:00", "expires_at": "2026-11-27 10:00:00",
     "status": "used", "used_name": "Alexandru Constantinescu-Popescu", "used_access": "pending"}],
    "limit": 5, "active": 1, "days": 7}
_ME = {"id": 1, "lang": "ro", "theme": "telegram", "since": "2026-01-10 10:00:00", "bot_username": "x",
       "share_mode": "start", "added": 120, "total": 373, "liked": 12}
_PLAYLISTS = {"playlists": [{"id": i, "name": f"Playlist cu nume lung numărul {i}", "count": 30 + i, "covers": [],
                             "owner_id": 1, "is_public": False, "description": ""} for i in range(1, 7)]}

FAKE = {"api/me": _ME, "api/stats": _STATS, "api/invites": _INVITES,
        "api/songs": {"songs": _SONGS, "total": len(_SONGS)}, "api/top": {"songs": _SONGS[:5]},
        "api/playlists": _PLAYLISTS,
        "api/web_sessions": {"sessions": [], "limit": 5},
        "api/web_link": {"token": "T" * 43, "days": 30, "id": 1}}

PLAY = ("const s=window.__songs[0]; play(s, window.__songs, 'Test');")
SCREENS = {
    "songs": "",
    "playlists": 'showTab("playlists");',
    "profile": 'showTab("profile");',
    "stats": 'showTab("profile"); setTimeout(openStats, 150);',
    "invites": 'showTab("profile"); setTimeout(openInvites, 150);',
    "player": PLAY + " setTimeout(openNp, 150);",
    "queue": PLAY + " setTimeout(() => { openNp(); openQueue(); }, 150);",
    "mini": PLAY,
}

MEASURE = r"""
(() => {
  const W = window.innerWidth, H = window.innerHeight, out = {overflow: [], small: [], offscreen: []};
  const clipped = (el) => { for (let p = el.parentElement; p; p = p.parentElement) {
      const o = getComputedStyle(p).overflowX; if (o === "auto" || o === "scroll" || o === "hidden") return true; }
    return false; };
  const visible = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && +cs.opacity !== 0; };
  for (const el of document.querySelectorAll("body *")) {
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.right > W + 1 && !clipped(el) && getComputedStyle(el).position !== "fixed" || (getComputedStyle(el).position === "fixed" && r.right > W + 1 && r.left >= 0 && r.width < W))
      out.overflow.push((el.id ? "#" + el.id : el.tagName.toLowerCase() + "." + [...el.classList].join(".")) + " right=" + Math.round(r.right));
  }
  if (document.documentElement.scrollWidth > W + 1) out.overflow.unshift("document scrollWidth=" + document.documentElement.scrollWidth);
  for (const el of document.querySelectorAll("button, nav#tabs button, .np-tools button, li[onclick]")) {
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.bottom < 0 || r.top > H) continue;
    if (Math.min(r.width, r.height) < %MIN%) out.small.push((el.id || el.className || el.tagName) + " " + Math.round(r.width) + "x" + Math.round(r.height));
  }
  const npOpen = () => document.getElementById("np").classList.contains("open");
  const must = { "#npPlay": npOpen, "#np .np-tools": npOpen, "nav#tabs": () => !document.getElementById("np").classList.contains("open") };
  for (const [sel, when] of Object.entries(must)) {
    const el = document.querySelector(sel); if (!el || !when()) continue;
    const r = el.getBoundingClientRect();
    if (r.top < 0 || r.bottom > H + 1 || r.left < 0 || r.right > W + 1) out.offscreen.push(sel + " " + JSON.stringify([Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)]));
  }
  parent.postMessage("__uimatrix" + JSON.stringify(out), "*");
})();
""".replace("%MIN%", str(MIN_TAP))


def find_chrome() -> str | None:
    for c in (os.environ.get("CHROME"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
              shutil.which("chrome")):
        if c and Path(c).exists():
            return c
    return None


def build_page(action: str, safari: bool = False, tg_extra: str = "", probe: str | None = None,
               auto_browser: bool = False, ua: str | None = None) -> str:
    """`probe`: expresie JS evaluată după acțiune; rezultatul ei înlocuiește măsurătorile (vezi run)."""
    html = INDEX.read_text(encoding="utf-8")
    html = html.replace('<script src="https://telegram.org/js/telegram-web-app.js"></script>', "")
    tg = "" if safari else """
window.Telegram = { WebApp: { initData: "fake", initDataUnsafe: { user: { id: 1, first_name: "Alex" } },
  ready(){}, expand(){}, setHeaderColor(){}, setBackgroundColor(){}, setBottomBarColor(){}, disableVerticalSwipes(){},
  isVersionAtLeast(){ return true; }, BackButton: { show(){}, hide(){}, onClick(){} },
  HapticFeedback: { impactOccurred(){}, notificationOccurred(){} }, openTelegramLink(){}, openLink(u, o){ window.__opened = [u, o]; },
  enableClosingConfirmation(){}, disableClosingConfirmation(){}, onEvent(){}, %EXTRA% } };""".replace("%EXTRA%", tg_extra)
    measure = MEASURE if probe is None else (
        'parent.postMessage("__uimatrix" + JSON.stringify({ value: (() => { ' + probe + ' })() }), "*");')
    stub = f"""<style>*, *::before, *::after {{ transition: none !important; animation: none !important; }}</style><script>
{'Object.defineProperty(navigator, "userAgent", { get: () => ' + json.dumps(ua) + ' });' if ua else ''}
try {{ localStorage.setItem("theme", "telegram"); localStorage.setItem("autoBrowser", "{'1' if auto_browser else '0'}"); {'localStorage.setItem("webToken", "fake");' if safari else ''} }} catch (e) {{}}
{tg}
window.__songs = {json.dumps(_SONGS)};
const FAKE = {json.dumps(FAKE)};
window.__calls = [];
window.fetch = async (path, opts) => {{
  let body = null; try {{ body = opts && opts.body ? JSON.parse(opts.body) : null; }} catch (e) {{}}
  window.__calls.push({{ path: String(path), body }});
  const key = Object.keys(FAKE).find((k) => String(path).startsWith(k));
  return {{ ok: true, status: 200, json: async () => key ? FAKE[key] : {{}} }};
}};
// EventSource fals: testele pot „trimite” evenimente de pe server cu window.__sse(nume, date)
window.__esL = {{}};
window.EventSource = function (url) {{ window.__esUrl = url; const es = {{ readyState: 1,
  addEventListener(n, f) {{ (window.__esL[n] = window.__esL[n] || []).push(f); }}, close() {{}} }};
  setTimeout(() => es.onopen && es.onopen(), 0); return es; }};
EventSource.CLOSED = 2;
window.__sse = (n, d) => (window.__esL[n] || []).forEach((f) => f({{ data: JSON.stringify(d) }}));
HTMLMediaElement.prototype.play = function () {{ return Promise.resolve(); }};
setTimeout(() => {{ try {{ {action} }} catch (e) {{ document.title = "ERR " + e; }} }}, 500);
setTimeout(() => {{ {measure} }}, 3000);
</script>"""
    return html.replace("<head>", "<head>" + stub, 1)


HOST = """<!doctype html><meta charset="utf-8"><body style="margin:0;background:#777">
<iframe src="%SRC%" style="border:0;display:block;width:%W%px;height:%H%px"></iframe>
<script>addEventListener("message", (e) => { if (typeof e.data !== "string" || !e.data.startsWith("__uimatrix")) return;
  const p = document.createElement("pre"); p.id = "__uimatrix"; p.textContent = e.data.slice(10); document.body.appendChild(p); });</script>"""


def run(chrome: str, page: Path, size: tuple[int, int], shot: Path | None) -> dict:
    # Chrome headless nu face ferestre mai înguste de ~500 px, așa că pagina stă într-un iframe de mărimea exactă
    w, h = size
    host = page.with_name(f"{page.stem}.{w}x{h}.host.html")
    host.write_text(HOST.replace("%SRC%", page.name).replace("%W%", str(w)).replace("%H%", str(h)), encoding="utf-8")
    page = host
    base = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={max(w, 600)},{h}",
            "--virtual-time-budget=5000", "--force-device-scale-factor=1"]
    dom = subprocess.run(base + ["--dump-dom", page.as_uri()], capture_output=True, timeout=90).stdout.decode("utf-8", "replace")
    if shot is not None:
        subprocess.run(base + [f"--screenshot={shot}", page.as_uri()], capture_output=True, timeout=90)
    m = re.search(r'<pre id="__uimatrix">(.*?)</pre>', dom, re.S)
    if not m:
        return {"error": "nu am putut măsura (pagina n-a pornit?)", "title": re.search(r"<title>(.*?)</title>", dom).group(1) if "<title>" in dom else ""}
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "ui_matrix"))
    ap.add_argument("--screens", default=",".join(SCREENS))
    ap.add_argument("--viewports", default=",".join(VIEWPORTS))
    ap.add_argument("--shots", action="store_true")
    ap.add_argument("--safari", action="store_true", help="și varianta fără Telegram (modul Safari)")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    chrome = find_chrome()
    if not chrome:
        print("Chrome nu e instalat", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report, problems = {}, 0
    modes = [False, True] if args.safari else [False]
    for safari in modes:
        for screen in args.screens.split(","):
            page = out / f"{'safari-' if safari else ''}{screen}.html"
            page.write_text(build_page(SCREENS[screen], safari), encoding="utf-8")
            for vp in args.viewports.split(","):
                key = f"{'safari:' if safari else ''}{screen}@{vp}"
                res = run(chrome, page, VIEWPORTS[vp], (out / f"{key.replace(':', '-').replace('@', '_')}.png") if args.shots else None)
                bad = res.get("error") or res.get("overflow") or res.get("offscreen") or res.get("small")
                problems += bool(bad)
                report[key] = res
                print(("✗ " if bad else "✓ ") + key,
                      "" if not bad else json.dumps({k: v for k, v in res.items() if v}, ensure_ascii=False)[:300])
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{problems} combinații cu probleme · raport: {out / 'report.json'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
