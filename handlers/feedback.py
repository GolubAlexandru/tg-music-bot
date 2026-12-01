"""🐞 Raportează un bug / 💡 Propune ceva: butoane, /bug, /idee și preluarea mesajelor (vezi services/feedback.py).

Routerul e PRIMUL: cât timp utilizatorul scrie un raport, textul / pozele / video-urile lui nu trebuie să
ajungă la căutare, la descărcare sau la recunoașterea muzicii. Comenzile (/start…) și butoanele meniului
de jos nu sunt preluate: ele închid raportul și merg mai departe normal.
"""

import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, Filter
from aiogram.types import CallbackQuery, Message, TelegramObject

from i18n import all_variants, t
from keyboards import MENU_KEYS, feedback_done_keyboard
from services import feedback

log = logging.getLogger("music_bot.feedback")

router = Router(name="feedback")

_MENU_KEYS = MENU_KEYS


class InFeedback(Filter):
    """Mesaj obișnuit (nu comandă, nu buton de meniu) de la cineva care scrie un raport."""

    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        if user is None or feedback.active(user.id) is None:
            return False
        text = getattr(event, "text", None) or ""
        if text.startswith("/") or any(text in all_variants(k) for k in _MENU_KEYS):
            feedback.finish(user.id)            # a ieșit din raport cu o comandă / din meniu
            return False
        return True


async def _start(bot: Bot, chat_id: int, user_id: int, kind: str, lang: str) -> None:
    feedback.start(user_id, kind)
    await bot.send_message(chat_id, t(lang, f"fb_{kind}_start"), reply_markup=feedback_done_keyboard(lang))


@router.message(Command("bug"))
@router.message(F.text.in_(all_variants("btn_bug")))
async def cmd_bug(message: Message, bot: Bot, lang: str) -> None:
    await _start(bot, message.chat.id, message.from_user.id, "bug", lang)


@router.message(Command("idee", "idea"))
@router.message(F.text.in_(all_variants("btn_idea")))
async def cmd_idea(message: Message, bot: Bot, lang: str) -> None:
    await _start(bot, message.chat.id, message.from_user.id, "idea", lang)


@router.callback_query(F.data.in_({"fb:bug", "fb:idea", "fb:done", "fb:cancel"}))
async def cb_feedback(callback: CallbackQuery, bot: Bot, lang: str) -> None:
    action = callback.data.split(":", 1)[1]
    uid = callback.from_user.id
    await callback.answer()
    if action in feedback.KINDS:
        await _start(bot, uid, uid, action, lang)
        return
    session = feedback.finish(uid)
    if action == "cancel" or not session or not session["count"]:
        await bot.send_message(uid, t(lang, "fb_cancelled"))
        return
    await bot.send_message(uid, t(lang, f"fb_thanks_{session['kind']}"))


@router.message(InFeedback())
async def on_feedback(message: Message, bot: Bot, lang: str) -> None:
    session = feedback.active(message.from_user.id)
    sent = await feedback.forward(bot, message, session)
    if not sent:
        await message.answer(t(lang, "fb_failed"))
    elif feedback.should_ack(session):
        await message.answer(t(lang, "fb_got"), reply_markup=feedback_done_keyboard(lang))
