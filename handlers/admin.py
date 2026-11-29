"""Comenzi doar pentru admini (ADMIN_USER_IDS): decizii pe cereri de acces, /users, /allow, /remove.

Fiecare handler verifică adminul pe server (filtrul IsAdmin): datele unui buton vin de la client și
nu sunt de încredere. Pentru ceilalți, comenzile nu există — mesajul merge mai departe la textul liber.
"""

import contextlib
import html
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, Filter
from aiogram.types import CallbackQuery, Message, TelegramObject

import access_control
import config
from access_control import Result
from i18n import t
from keyboards import lang_keyboard
from runtime import db

log = logging.getLogger("music_bot.access")

router = Router(name="admin")


class IsAdmin(Filter):
    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        ok = user is not None and access_control.is_admin(user.id)
        if not ok:
            log.debug("Comandă de admin ignorată pentru %s", getattr(user, "id", None))
        return ok


def _user_label(user_id: int) -> str:
    row = db.get_user(user_id)
    name = (row["first_name"] or "") if row else ""
    username = f" @{row['username']}" if row and row["username"] else ""
    return f"<code>{user_id}</code> {html.escape(name)}{html.escape(username)}".rstrip()


def _lines(ids_or_rows, fmt) -> str:
    lines = [fmt(x) for x in ids_or_rows]
    return "\n".join(lines) if lines else "—"


async def _tell_user(bot: Bot, user_id: int, key: str, approved: bool) -> None:
    row = db.get_user(user_id)
    lang = row["lang"] if row and row["lang"] else None
    with contextlib.suppress(TelegramAPIError):  # utilizatorul poate să fi blocat botul
        await bot.send_message(user_id, t(lang, key), reply_markup=lang_keyboard() if approved else None)


def _parse_id(command: CommandObject) -> int | None:
    try:
        return int((command.args or "").strip())
    except ValueError:
        return None


# ---------------------------------------------------------------- butoanele din cererea de acces

@router.callback_query(F.data.regexp(r"^acc:(ok|no):\d+$"), IsAdmin())
async def cb_access(callback: CallbackQuery, bot: Bot, lang: str) -> None:
    _, action, raw_id = callback.data.split(":")
    user_id, admin = int(raw_id), callback.from_user
    if action == "ok":
        result = access_control.approve(user_id, admin.id)
    else:
        result = access_control.reject(user_id, admin.id)

    if result is not Result.OK:
        state = access_control.APPROVED if access_control.is_allowed(user_id) else db.access_state(user_id)
        await callback.answer(t(lang, "access_decided", state=state or "—"), show_alert=True)
        return

    key = "access_ok_admin" if action == "ok" else "access_no_admin"
    with contextlib.suppress(TelegramAPIError):
        await callback.message.edit_text(
            f"{callback.message.html_text}\n\n{t(lang, key, admin=html.escape(admin.full_name))}",
            reply_markup=None,
        )
    await callback.answer()
    if action == "ok":
        await _tell_user(bot, user_id, "access_approved_user", approved=True)
    else:
        await _tell_user(bot, user_id, "access_rejected_user", approved=False)


# ---------------------------------------------------------------- comenzi

@router.message(Command("users"), IsAdmin())
async def cmd_users(message: Message, lang: str) -> None:
    rows = db.access_list()
    approved = [r for r in rows if r["access"] == access_control.APPROVED]
    pending = [r for r in rows if r["access"] == access_control.PENDING]
    await message.answer(t(
        lang, "users_list",
        env=_lines(sorted(config.ALLOWED_USER_IDS), _user_label),
        approved=_lines(approved, lambda r: _user_label(r["user_id"])),
        pending=_lines(pending, lambda r: _user_label(r["user_id"])),
    ))


@router.message(Command("allow"), IsAdmin())
async def cmd_allow(message: Message, command: CommandObject, bot: Bot, lang: str) -> None:
    user_id = _parse_id(command)
    if user_id is None:
        await message.answer(t(lang, "admin_usage_id", cmd="allow"))
        return
    if access_control.approve(user_id, message.from_user.id) is Result.OK:
        await message.answer(t(lang, "allow_ok", id=user_id))
        await _tell_user(bot, user_id, "access_approved_user", approved=True)
    else:
        await message.answer(t(lang, "allow_already", id=user_id))


@router.message(Command("remove"), IsAdmin())
async def cmd_remove(message: Message, command: CommandObject, lang: str) -> None:
    user_id = _parse_id(command)
    if user_id is None:
        await message.answer(t(lang, "admin_usage_id", cmd="remove"))
        return
    result = access_control.remove(user_id, message.from_user.id)
    key = {Result.OK: "remove_ok", Result.ENV_USER: "remove_env", Result.SELF: "remove_self",
           Result.ALREADY: "remove_none"}[result]
    await message.answer(t(lang, key, id=user_id))
