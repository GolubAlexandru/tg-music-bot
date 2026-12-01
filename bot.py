"""Bot personal de Telegram: trimite-i un link și primești melodia ca MP3.

Punctul de intrare (pornit de start_bot.bat): jurnal, blocarea instanței, baza de date, aplicația
(Mini App), comenzile și polling-ul. Logica e în handlers/, services/ și jobs.py.
"""

import asyncio
import contextlib
import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, BotCommandScopeChat, MenuButtonCommands, MenuButtonDefault

import access_control
import config
import handlers
import importer
import instance_lock
import jobs
import runtime
import tunnel
from handlers.profile import apply_language, set_menu_button
from i18n import COMMAND_KEYS, COMMAND_NAMES, DEFAULT_LANG, LANGS, t
from services.delivery import obtain_song, send_by_file_id
from services.dispatch import handle_link
from services import menu_sync, updater
from services.importing import import_link
from webapp import MusicWebApp

log = logging.getLogger("music_bot")

ALREADY_RUNNING_EXIT = 3   # start_bot.bat nu repornește botul la codul ăsta
LOCK_PATH = config.DATA_DIR / "bot.lock"


async def start_webapp(bot: Bot):
    """Pornește serverul aplicației și (dacă e nevoie) tunelul. Întoarce (runner, proces_tunel)."""
    web_app = MusicWebApp(
        bot, runtime.get_db(),
        send=lambda chat_id, row: send_by_file_id(bot, chat_id, row),
        download=lambda chat_id, url: handle_link(bot, chat_id, url),
        set_lang=lambda user_id, lang: apply_language(bot, user_id, lang),
        # Din aplicație, orice playlist (inclusiv YouTube / SoundCloud) devine playlist în aplicație.
        import_playlist=lambda user_id, url: import_link(bot, user_id, url),
        fetch_song=lambda user_id, url: obtain_song(
            bot, user_id, importer.SourceTrack(title="", artist="", source_url=url, direct_url=url), silent=True),
    )
    try:
        runner = await web_app.start(config.WEBAPP_PORT)
    except OSError as exc:
        log.error("Nu pot porni serverul aplicației pe portul %s: %s", config.WEBAPP_PORT, exc)
        return None, None

    tunnel_proc = None
    url = config.WEBAPP_URL
    if not url and config.CLOUDFLARED_PATH:
        try:
            tunnel_proc, url = await tunnel.start_quick_tunnel(config.CLOUDFLARED_PATH, config.WEBAPP_PORT)
        except Exception as exc:
            log.error("Tunelul Cloudflare n-a pornit: %s", exc)
    if not url:
        log.warning("Aplicația din Telegram e dezactivată (nu am link HTTPS public).")
        with contextlib.suppress(TelegramAPIError):
            await bot.set_chat_menu_button(menu_button=MenuButtonDefault())
        return runner, tunnel_proc

    webapp_url = url.rstrip("/") + "/"
    runtime.set_webapp_url(webapp_url)
    # „Menu” nativ: lista comenzilor (playerul primul); playerul se deschide cu /app sau butonul 🎵 Player
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    for user in runtime.db.users_with_lang():
        if access_control.is_allowed(user["user_id"]):   # nu și celor scoși / refuzați
            await set_menu_button(bot, user["user_id"], user["lang"])
    log.info("Aplicația e disponibilă la %s", webapp_url)
    return runner, tunnel_proc


async def set_commands(bot: Bot) -> None:
    def commands(lang: str) -> list[BotCommand]:
        return [BotCommand(command=name, description=t(lang, key))
                for name, key in zip(COMMAND_NAMES[lang], COMMAND_KEYS)]

    await bot.set_my_commands(commands(DEFAULT_LANG))
    for lang in LANGS:
        await bot.set_my_commands(commands(lang), language_code=lang)
    # Adminii văd în meniu și comenzile lor (ceilalți nu le văd și nici nu le pot folosi).
    for admin in config.ADMIN_USER_IDS:
        lang = runtime.user_lang(admin)
        admin_cmds = commands(lang) + [BotCommand(command="users", description=t(lang, "cmd_users")),
                                       BotCommand(command="update", description=t(lang, "cmd_update")),
                                       BotCommand(command="anunt", description=t(lang, "cmd_announce"))]
        with contextlib.suppress(TelegramAPIError):  # adminul n-a pornit încă botul
            await bot.set_my_commands(admin_cmds, scope=BotCommandScopeChat(chat_id=admin))


async def send_restart_notice(bot: Bot) -> None:
    """După o repornire cerută de /update: „actualizat X → Y” adminului care a cerut-o (o singură dată)."""
    raw = runtime.db.get_meta(updater.RESTART_NOTICE_KEY)
    if not raw:
        return
    runtime.db.set_meta(updater.RESTART_NOTICE_KEY, "")
    try:
        notice = json.loads(raw)
        chat_id = int(notice["chat_id"])
    except (ValueError, KeyError, TypeError):
        log.warning("Notă de repornire invalidă: %r", raw)
        return
    with contextlib.suppress(TelegramAPIError):
        await bot.send_message(chat_id, t(runtime.user_lang(chat_id), "update_done",
                                          old=notice.get("old", "?"), new=notice.get("new", "?")))
    log.info("Notă de repornire trimisă lui %s", chat_id)


def setup_logging() -> None:
    """Jurnal în consolă și în logs/bot.log (util când botul pornește din Task Scheduler)."""
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    (config.DATA_DIR / "logs").mkdir(exist_ok=True)
    file_handler = RotatingFileHandler(config.DATA_DIR / "logs" / "bot.log", maxBytes=2 * 1024 * 1024,
                                       backupCount=3, encoding="utf-8")
    console = logging.StreamHandler()
    for handler in (file_handler, console):
        handler.setFormatter(fmt)
    logging.basicConfig(level=config.LOG_LEVEL, handlers=[file_handler, console])


async def main() -> int:
    """Întoarce codul de ieșire: 0 = oprire normală, RESTART_EXIT = repornire cerută de /update."""
    setup_logging()
    lock = instance_lock.InstanceLock(LOCK_PATH)
    if not lock.acquire():
        log.error("Botul rulează deja (PID %s); a doua copie nu pornește.",
                  instance_lock.read_owner_pid(LOCK_PATH) or "?")
        sys.exit(ALREADY_RUNNING_EXIT)
    log.info("Blocare obținută: %s (PID %s)", LOCK_PATH.name, os.getpid())
    if not config.FFMPEG_PATH:
        sys.exit("[EROARE] Nu găsesc ffmpeg. Instalează-l sau setează FFMPEG_PATH în .env.")

    runtime.init_db()   # abia acum, după blocare: a doua copie nu atinge baza
    access_control.load()
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    handlers.setup(dp)
    runtime.set_dispatcher(dp)

    await set_commands(bot)
    runner, tunnel_proc = await start_webapp(bot)
    log.info("Botul pornește. Utilizatori permiși: %s din .env + %s aprobați din Telegram",
             len(config.ALLOWED_USER_IDS), len(access_control.approved_ids()))
    maint = asyncio.create_task(jobs.maintenance_loop(bot))  # nu blochează pornirea
    backfill = asyncio.create_task(jobs.color_backfill())
    runtime.spawn_bg(menu_sync.sync_all(bot))                 # meniul de jos nou → la toți, silențios, o dată
    await send_restart_notice(bot)
    try:
        await dp.start_polling(bot)
    finally:
        maint.cancel()
        backfill.cancel()
        if tunnel_proc and tunnel_proc.returncode is None:
            tunnel_proc.kill()
        if runner:
            await runner.cleanup()
        runtime.get_db().close()
        lock.release()
    if runtime.restart_requested:
        log.info("Ies cu codul %s: supervizorul (systemd / start_bot.bat) repornește botul", runtime.RESTART_EXIT)
        return runtime.RESTART_EXIT
    return 0


if __name__ == "__main__":
    exit_code = 0
    with contextlib.suppress(KeyboardInterrupt):
        exit_code = asyncio.run(main())
    sys.exit(exit_code or 0)
