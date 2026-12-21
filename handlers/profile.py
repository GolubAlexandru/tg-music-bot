"""Limbă, profil, /start (inclusiv linkurile de playlist distribuite), ajutor, /app."""

import contextlib
import html
import logging
from urllib.parse import urlencode

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, LinkPreviewOptions, MenuButtonCommands, Message, User, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

import access_control
import config
import invites
from services import bg_queue, menu_sync
import runtime
from formatting import format_date
from i18n import LANGS, all_variants, t
from keyboards import app_keyboard, feedback_keyboard, lang_keyboard, lang_label, main_menu
from runtime import db

log = logging.getLogger("music_bot.profile")

router = Router(name="profile")


async def set_menu_button(bot: Bot, chat_id: int, lang: str) -> None:
    """Butonul de lângă câmpul de scris = „Menu” nativ Telegram: la apăsare se desface lista tuturor comenzilor
    (playerul e primul, /app). Înlocuiește butonul vechi „🎵 Muzică” setat per chat."""
    with contextlib.suppress(TelegramAPIError):
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=MenuButtonCommands())


async def send_help(bot: Bot, chat_id: int, lang: str) -> None:
    buttons = {k: t(lang, k) for k in ("btn_history", "btn_random", "btn_search", "btn_profile", "btn_help")}
    me = await bot.me()  # aiogram îl ține minte după primul apel
    await bot.send_message(chat_id, t(lang, "help", bot=me.username, **buttons),
                           reply_markup=main_menu(lang, access_control.is_admin(chat_id)))
    menu_sync.mark(chat_id)
    if kb := app_keyboard(lang):
        await bot.send_message(chat_id, t(lang, "app_prompt"), reply_markup=kb)
    await bot.send_message(chat_id, t(lang, "fb_prompt"), reply_markup=feedback_keyboard(lang))


async def apply_language(bot: Bot, user_id: int, new_lang: str) -> None:
    """Salvează limba și actualizează meniul. Folosit din chat și din aplicație."""
    first_time = not (db.get_user(user_id) or {"lang": None})["lang"]
    db.set_lang(user_id, new_lang)
    await set_menu_button(bot, user_id, new_lang)
    if first_time:
        await bot.send_message(user_id, t(new_lang, "lang_set"))
        await send_help(bot, user_id, new_lang)
    else:
        await bot.send_message(user_id, t(new_lang, "lang_set"),
                               reply_markup=main_menu(new_lang, access_control.is_admin(user_id)))
        menu_sync.mark(user_id)


async def send_profile(message: Message, user: User, lang: str) -> None:
    row = db.get_user(user.id)
    stats = db.stats(user.id)
    name = html.escape(user.full_name)
    if user.username:
        name += f" (@{html.escape(user.username)})"
    # câmpul se numește {language}: „lang” e deja primul argument al lui t() (dădea TypeError)
    log.debug("[FIX] send_profile: profil pentru %s în limba %s", user.id, lang)
    text = t(lang, "profile", name=name, id=user.id, language=LANGS[lang],
             added=stats["added"], total=stats["total"], since=format_date(row["created_at"] if row else None))

    kb = InlineKeyboardBuilder()
    for code, label in LANGS.items():
        kb.button(text=lang_label(code, label, code == lang), callback_data=f"lang:{code}")
    sizes = [3]
    url = runtime.get_webapp_url()
    if url:
        kb.button(text=t(lang, "app_btn"), web_app=WebAppInfo(url=url))
        sizes.append(1)
    kb.adjust(*sizes)
    await message.answer(text, reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(callback: CallbackQuery, lang: str | None) -> None:
    new_lang = callback.data.split(":", 1)[1]
    if new_lang not in LANGS:
        await callback.answer()
        return
    if new_lang == lang:
        await callback.answer(t(lang, "lang_set"))
        return
    await callback.answer()
    with contextlib.suppress(TelegramAPIError):
        await callback.message.delete()
    await apply_language(callback.bot, callback.from_user.id, new_lang)


@router.message(Command("limba", "language", "lang"))
@router.message(F.text.in_(all_variants("btn_lang")))
async def cmd_language(message: Message, lang: str) -> None:
    await message.answer(t(lang, "choose_lang"), reply_markup=lang_keyboard(lang))


@router.message(Command("profil", "profile"))
@router.message(F.text.in_(all_variants("btn_profile")))
async def cmd_profile(message: Message, lang: str) -> None:
    await send_profile(message, message.from_user, lang)


@router.message(CommandStart(deep_link=True, magic=F.args.regexp(r"^pl_\d+$")))
async def cmd_start_playlist(message: Message, command: CommandObject, lang: str) -> None:
    """Link de playlist distribuit (t.me/bot?start=pl_<id>) → buton care deschide aplicația pe el."""
    row = db.get_playlist(int(command.args[3:]))
    if not row or (row["owner_id"] != message.from_user.id and not row["is_public"]):
        await message.answer(t(lang, "shared_pl_missing"))
        return
    url = runtime.get_webapp_url()
    if not url:
        await message.answer(t(lang, "app_off"))
        return
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "shared_pl_open"), web_app=WebAppInfo(url=f"{url}?pl={row['id']}"))
    await message.answer(t(lang, "shared_pl", name=html.escape(row["name"]), owner=html.escape(row["owner_name"] or "—"),
                           count=row["count"]), reply_markup=kb.as_markup())


@router.message(CommandStart())
@router.message(Command("meniu", "menu", "help"))
@router.message(F.text.in_(all_variants("btn_help")))
async def cmd_start(message: Message, lang: str) -> None:
    await send_help(message.bot, message.chat.id, lang)


@router.message(Command("invita", "invite"))
@router.message(F.text.in_(all_variants("btn_invite")))
async def cmd_invite(message: Message, bot: Bot, lang: str) -> None:
    """Link de invitație pentru un prieten (adminul tot confirmă accesul)."""
    try:
        row = invites.create(message.from_user.id)
    except invites.LimitReached:
        await message.answer(t(lang, "invite_limit", n=invites.MAX_ACTIVE))
        return
    me = await bot.me()
    url = invites.link(me.username, row["code"])
    share = "https://t.me/share/url?" + urlencode({"url": url, "text": t(lang, "invite_share_text")})
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "invite_share_btn"), url=share)
    key = "invite_link_open" if config.OPEN_ACCESS else "invite_link"
    await message.answer(t(lang, key, link=url, days=invites.INVITE_DAYS), reply_markup=kb.as_markup(),
                         link_preview_options=LinkPreviewOptions(is_disabled=True))


@router.message(Command("app"))
@router.message(F.text.in_(all_variants("btn_app")))
async def cmd_app(message: Message, lang: str) -> None:
    if kb := app_keyboard(lang):
        await message.answer(t(lang, "app_open"), reply_markup=kb)
    else:
        await message.answer(t(lang, "app_off"))


@router.callback_query(F.data == "bgq:stop")
async def cb_bgq_stop(callback: CallbackQuery, lang: str) -> None:
    """„Oprește trimiterea” — oprește doar trimiterea celui care apasă."""
    if bg_queue.stop(callback.from_user.id):
        await callback.answer()
    else:
        await callback.answer(t(lang, "bgq_nothing"))
