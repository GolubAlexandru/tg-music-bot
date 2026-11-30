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
CASES = [(screen, vp) for screen in ("songs", "profile", "player", "invites")
         for vp in ("iphone-se-1", "landscape", "tablet")]


@pytest.mark.parametrize(("screen", "viewport"), CASES)
def test_screen_fits(tmp_path, screen, viewport):
    page = tmp_path / f"{screen}.html"
    page.write_text(ui_matrix.build_page(ui_matrix.SCREENS[screen]), encoding="utf-8")
    res = ui_matrix.run(ui_matrix.find_chrome(), page, ui_matrix.VIEWPORTS[viewport], None)
    assert not res.get("error"), res
    assert res["overflow"] == [], f"iese din ecran în dreapta: {res['overflow']}"
    assert res["offscreen"] == [], f"comenzi în afara ecranului: {res['offscreen']}"
    assert res["small"] == [], f"butoane prea mici pentru deget: {res['small']}"


def test_sleep_timer_is_gone():
    html = ui_matrix.INDEX.read_text(encoding="utf-8")
    assert "npSleep" not in html and "sleepTimer" not in html and "sleep_" not in html
