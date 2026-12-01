"""Tastaturile botului (meniul de jos, limbi, butonul aplicației, lista de piese)."""

from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

import runtime
from formatting import song_label
from i18n import LANGS, t


MENU_ROWS = [
    ["btn_app", "btn_history", "btn_random"],
    ["btn_search", "btn_profile", "btn_help"],
    ["btn_invite", "btn_bug", "btn_idea"],
]
# limba: din Profil și din butonul „Menu” (/limba); butonul vechi din meniu încă e recunoscut
ADMIN_ROW = ["btn_users", "btn_update", "btn_announce"]
# toate butoanele meniului (inclusiv admin) — un raport de bug în curs se închide la apăsarea oricăruia
MENU_KEYS = [k for row in MENU_ROWS + [ADMIN_ROW] for k in row] + ["btn_lang"]


def menu_signature() -> str:
    """Versiunea meniului de jos: se schimbă singură când se schimbă butoanele sau textele lor."""
    import hashlib
    labels = [t(lang, key) for lang in LANGS for row in MENU_ROWS + [ADMIN_ROW] for key in row]
    return hashlib.sha1("|".join(labels).encode()).hexdigest()[:12]


def main_menu(lang: str, admin: bool = False) -> ReplyKeyboardMarkup:
    rows = MENU_ROWS + ([ADMIN_ROW] if admin else [])
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, key)) for key in row] for row in rows],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=t(lang, "placeholder"),
    )


def lang_label(code: str, label: str, selected: bool) -> str:
    """„✅ Русский” în loc de „✓ 🇷🇺 Русский”: aceeași lățime, nu se taie pe telefoanele înguste."""
    return "✅ " + label.split(" ", 1)[1] if selected else label


def lang_keyboard(current: str | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code, label in LANGS.items():
        kb.button(text=lang_label(code, label, code == current), callback_data=f"lang:{code}")
    kb.adjust(3)
    return kb.as_markup()


def app_keyboard(lang: str) -> InlineKeyboardMarkup | None:
    url = runtime.get_webapp_url()
    if not url:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "app_btn"), web_app=WebAppInfo(url=url))
    return kb.as_markup()


def feedback_keyboard(lang: str) -> InlineKeyboardMarkup:
    """🐞 Raportează un bug / 💡 Propune ceva."""
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_bug"), callback_data="fb:bug")
    kb.button(text=t(lang, "btn_idea"), callback_data="fb:idea")
    kb.adjust(2)
    return kb.as_markup()


def feedback_done_keyboard(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "fb_btn_done"), callback_data="fb:done")
    kb.button(text=t(lang, "fb_btn_cancel"), callback_data="fb:cancel")
    kb.adjust(2)
    return kb.as_markup()


def announce_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Butoanele anunțului: playerul (dacă e pornit), bug, propunere."""
    kb = InlineKeyboardBuilder()
    url = runtime.get_webapp_url()
    if url:
        kb.button(text=t(lang, "app_btn"), web_app=WebAppInfo(url=url))
    kb.button(text=t(lang, "btn_bug"), callback_data="fb:bug")
    kb.button(text=t(lang, "btn_idea"), callback_data="fb:idea")
    kb.adjust(1, 2) if url else kb.adjust(2)
    return kb.as_markup()


def announce_confirm_keyboard(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "announce_btn_send"), callback_data="ann:send")
    kb.button(text=t(lang, "fb_btn_cancel"), callback_data="ann:cancel")
    kb.adjust(2)
    return kb.as_markup()


def songs_keyboard(rows) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for row in rows:
        kb.button(text=song_label(row), callback_data=f"play:{row['id']}")
    kb.adjust(1)
    return kb.as_markup()


def access_keyboard(user_id: int, lang: str) -> InlineKeyboardMarkup:
    """Butoanele din cererea de acces trimisă adminilor."""
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "access_btn_ok"), callback_data=f"acc:ok:{user_id}")
    kb.button(text=t(lang, "access_btn_no"), callback_data=f"acc:no:{user_id}")
    kb.adjust(2)
    return kb.as_markup()


def update_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Butonul „Actualizează acum” din anunțul de yt-dlp nou."""
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "update_btn"), callback_data="upd:now")
    return kb.as_markup()


def bg_stop_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Butonul „Oprește trimiterea” din mesajul de început al trimiterii în fundal."""
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "bgq_stop_btn"), callback_data="bgq:stop")
    return kb.as_markup()
