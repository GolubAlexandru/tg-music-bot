"""Comenzi doar pentru admini (ADMIN_USER_IDS): cereri de acces, /users, /allow, /remove, /update.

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
from i18n import all_variants, t
import runtime
from keyboards import announce_confirm_keyboard, announce_keyboard, lang_keyboard, update_keyboard
from runtime import db, user_lang
from services import announce, updater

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


def _pending_label(row, lang: str) -> str:
    """Cerere în așteptare, cu cine a invitat-o (dacă a venit printr-o invitație)."""
    label = _user_label(row["user_id"])
    if row["invited_by"]:
        log.debug("[FIX] /users: %s invitat de %s", row["user_id"], row["invited_by"])
        label += " " + t(lang, "users_invited_by", inviter=_user_label(row["invited_by"]))
    return label


def _lines(ids_or_rows, fmt) -> str:
    lines = [fmt(x) for x in ids_or_rows]
    return "\n".join(lines) if lines else "—"


async def _tell_user(bot: Bot, user_id: int, key: str, approved: bool) -> None:
    row = db.get_user(user_id)
    lang = row["lang"] if row and row["lang"] else None
    with contextlib.suppress(TelegramAPIError):  # utilizatorul poate să fi blocat botul
        await bot.send_message(user_id, t(lang, key), reply_markup=lang_keyboard() if approved else None)


async def _tell_inviter(bot: Bot, user_id: int) -> None:
    """Cel care a invitat află că prietenul lui a primit acces."""
    row = db.get_user(user_id)
    inviter = row["invited_by"] if row else None
    if not inviter:
        return
    name = html.escape((row["first_name"] or "") or str(user_id))
    with contextlib.suppress(TelegramAPIError):
        await bot.send_message(inviter, t(user_lang(inviter), "invite_approved", name=name))
    log.info("Cel care a invitat (%s) a aflat că %s a primit acces", inviter, user_id)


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
        await _tell_inviter(bot, user_id)
    else:
        await _tell_user(bot, user_id, "access_rejected_user", approved=False)


# ---------------------------------------------------------------- comenzi

@router.message(Command("users"), IsAdmin())
@router.message(F.text.in_(all_variants("btn_users")), IsAdmin())
async def cmd_users(message: Message, lang: str) -> None:
    rows = db.access_list()
    approved = [r for r in rows if r["access"] == access_control.APPROVED]
    pending = [r for r in rows if r["access"] == access_control.PENDING]
    await message.answer(t(
        lang, "users_list",
        env=_lines(sorted(config.ALLOWED_USER_IDS | config.ADMIN_USER_IDS), _user_label),
        approved=_lines(approved, lambda r: _user_label(r["user_id"])),
        pending=_lines(pending, lambda r: _pending_label(r, lang)),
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
        await _tell_inviter(bot, user_id)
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


# ---------------------------------------------------------------- /update și butonul „Actualizează acum”

async def _do_update(bot: Bot, chat_id: int, lang: str) -> None:
    """În fundal: un singur mesaj de stare, editat la fiecare pas; repornire doar dacă totul a trecut."""
    status = await bot.send_message(chat_id, "⏳")
    lines: list[str] = []

    async def report(key: str, params: dict) -> None:
        lines.append(t(lang, key, **params))
        with contextlib.suppress(TelegramAPIError):
            await bot.edit_message_text("\n".join(lines), chat_id=chat_id, message_id=status.message_id)

    try:
        result = await updater.run_update(report, chat_id)
    except Exception:
        log.exception("/update a eșuat neașteptat")
        await report("update_failed", {"step": "?", "output": "vezi logs/bot.log"})
        return
    if result.status == "busy":
        await report("update_busy", {})
        return
    if result.status != "restart":
        return

    async def on_wait(count: int) -> None:
        await report("update_wait_imports", {"count": count})

    await runtime.wait_for_imports(on_wait)
    await runtime.request_restart()


@router.message(Command("update"), IsAdmin())
async def cmd_update(message: Message, bot: Bot, lang: str) -> None:
    log.info("/update cerut de %s", message.from_user.id)
    runtime.spawn_bg(_do_update(bot, message.chat.id, lang))


@router.message(F.text.in_(all_variants("btn_update")), IsAdmin())
async def btn_update(message: Message, lang: str) -> None:
    """Butonul din meniu cere întâi confirmare (/update pornește direct)."""
    await message.answer(t(lang, "update_ask"), reply_markup=update_keyboard(lang))


@router.message(Command("anunt", "announce"), IsAdmin())
@router.message(F.text.in_(all_variants("btn_announce")), IsAdmin())
async def cmd_announce(message: Message, lang: str) -> None:
    """Arată anunțul (cum îl vede fiecare) și cere confirmarea înainte de a-l trimite tuturor."""
    await message.answer(t(lang, "announce_text"), reply_markup=announce_keyboard(lang))
    await message.answer(t(lang, "announce_confirm", n=len(announce.recipients())),
                         reply_markup=announce_confirm_keyboard(lang))


@router.callback_query(F.data.in_({"ann:send", "ann:cancel"}), IsAdmin())
async def cb_announce(callback: CallbackQuery, bot: Bot, lang: str) -> None:
    await callback.answer()
    with contextlib.suppress(TelegramAPIError):
        await callback.message.edit_reply_markup(reply_markup=None)   # nu se poate apăsa de două ori
    if callback.data == "ann:cancel":
        await callback.message.answer(t(lang, "fb_cancelled"))
        return
    log.info("Anunț pornit de adminul %s", callback.from_user.id)
    await callback.message.answer(t(lang, "announce_sending"))

    async def run() -> None:
        ok, fail = await announce.send_all(bot)
        await bot.send_message(callback.from_user.id, t(lang, "announce_done", ok=ok, fail=fail))

    runtime.spawn_bg(run())


@router.callback_query(F.data == "upd:now", IsAdmin())
async def cb_update(callback: CallbackQuery, bot: Bot, lang: str) -> None:
    log.info("„Actualizează acum” apăsat de %s", callback.from_user.id)
    await callback.answer()
    with contextlib.suppress(TelegramAPIError):
        await callback.message.edit_reply_markup(reply_markup=None)
    runtime.spawn_bg(_do_update(bot, callback.message.chat.id, lang))
