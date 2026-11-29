"""Temele de culori ale aplicației (Mini App), alese de fiecare utilizator.

„telegram” (implicit) = culorile clientului Telegram, ca până acum. Celelalte 10 sunt definite în
webapp/index.html ca blocuri `html[data-theme="<id>"]`; testele verifică că lista de aici și CSS-ul coincid.
"""

DEFAULT = "telegram"
THEMES: tuple[str, ...] = (
    DEFAULT,
    "midnight", "amoled", "light", "ocean", "forest",
    "sunset", "neon", "rose", "coffee", "nord",
)


def is_valid(theme: object) -> bool:
    return isinstance(theme, str) and theme in THEMES
