"""Tastaturile botului (meniul de jos, limbi, butonul aplicației, lista de piese)."""

from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

import runtime
from formatting import song_label
from i18n import LANGS, t


def main_menu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_history")), KeyboardButton(text=t(lang, "btn_random"))],
            [KeyboardButton(text=t(lang, "btn_search")), KeyboardButton(text=t(lang, "btn_profile")),
             KeyboardButton(text=t(lang, "btn_help"))],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=t(lang, "placeholder"),
    )


def lang_keyboard(current: str | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code, label in LANGS.items():
        kb.button(text=f"✓ {label}" if code == current else label, callback_data=f"lang:{code}")
    kb.adjust(3)
    return kb.as_markup()


def app_keyboard(lang: str) -> InlineKeyboardMarkup | None:
    url = runtime.get_webapp_url()
    if not url:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "app_btn"), web_app=WebAppInfo(url=url))
    return kb.as_markup()


def songs_keyboard(rows) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for row in rows:
        kb.button(text=song_label(row), callback_data=f"play:{row['id']}")
    kb.adjust(1)
    return kb.as_markup()
