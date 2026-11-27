"""Handlerele Telegram, împărțite pe teme.

ORDINEA CONTEAZĂ: aiogram încearcă routerele în ordinea în care sunt incluse, iar primul handler
care se potrivește câștigă. Ordinea de mai jos e exact ordinea din vechiul bot.py (deep-link „pl_”
înaintea /start, butoanele meniului înaintea textului liber, on_other ultimul) și e verificată de
tests/test_router_order.py.
"""

from aiogram import Dispatcher

from handlers import fallback, imports, inline, library, links, media, profile
from handlers.access import AccessMiddleware

ROUTERS = (profile.router, imports.router, library.router, links.router, media.router, inline.router,
           fallback.router)


def setup(dp: Dispatcher) -> None:
    dp.message.outer_middleware(AccessMiddleware())
    dp.callback_query.outer_middleware(AccessMiddleware())
    dp.include_routers(*ROUTERS)
