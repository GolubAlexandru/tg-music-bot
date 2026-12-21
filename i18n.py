"""Traduceri pentru bot: română, engleză, rusă."""

LANGS = {"ro": "🇷🇴 Română", "en": "🇬🇧 English", "ru": "🇷🇺 Русский"}
DEFAULT_LANG = "en"

TEXTS: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------ limbă
    "choose_lang": {
        "ro": "🌐 Alege limba · Choose your language · Выберите язык",
        "en": "🌐 Alege limba · Choose your language · Выберите язык",
        "ru": "🌐 Alege limba · Choose your language · Выберите язык",
    },
    "lang_set": {
        "ro": "✅ Limba a fost setată: Română",
        "en": "✅ Language set: English",
        "ru": "✅ Язык установлен: Русский",
    },
    # ------------------------------------------------------------ meniu
    "btn_history": {"ro": "🕘 Istoric", "en": "🕘 History", "ru": "🕘 История"},
    "btn_random": {"ro": "🎲 Random", "en": "🎲 Random", "ru": "🎲 Случайная"},
    "btn_search": {"ro": "🔎 Caută", "en": "🔎 Search", "ru": "🔎 Поиск"},
    "btn_profile": {"ro": "👤 Profil", "en": "👤 Profile", "ru": "👤 Профиль"},
    "btn_help": {"ro": "ℹ️ Ajutor", "en": "ℹ️ Help", "ru": "ℹ️ Помощь"},
    "btn_app": {"ro": "🎵 Player", "en": "🎵 Player", "ru": "🎵 Плеер"},
    "btn_lang": {"ro": "🌐 Limba", "en": "🌐 Language", "ru": "🌐 Язык"},
    "btn_invite": {"ro": "👥 Invită", "en": "👥 Invite", "ru": "👥 Позвать"},
    "btn_users": {"ro": "🛠 Useri", "en": "🛠 Users", "ru": "🛠 Юзеры"},
    "btn_update": {"ro": "⬆️ Update", "en": "⬆️ Update", "ru": "⬆️ Обновить"},
    "btn_announce": {"ro": "📣 Anunț", "en": "📣 Notice", "ru": "📣 Анонс"},
    "menu_updated": {"ro": "⌨️ Butoanele de jos au revenit. Le ascunzi sau le arăți cu iconița ⌨️ din câmpul de scris.",
                     "en": "⌨️ The bottom buttons are back. Hide or show them with the ⌨️ icon in the text field.",
                     "ru": "⌨️ Кнопки внизу вернулись. Скрыть или показать их — значок ⌨️ в поле ввода."},
    "update_ask": {"ro": "⬆️ Actualizez yt-dlp și repornesc botul (~1 minut)?",
                   "en": "⬆️ Update yt-dlp and restart the bot (~1 minute)?",
                   "ru": "⬆️ Обновить yt-dlp и перезапустить бота (~1 минута)?"},
    "placeholder": {
        "ro": "Trimite un link sau scrie numele unei melodii…",
        "en": "Send a link or type a song name…",
        "ru": "Пришли ссылку или напиши название песни…",
    },
    "app_btn": {"ro": "🎵 Deschide playerul", "en": "🎵 Open the player", "ru": "🎵 Открыть плеер"},
    "app_prompt": {
        "ro": "📱 Sau folosește aplicația, cu toate melodiile și player:",
        "en": "📱 Or use the app, with all your songs and a player:",
        "ru": "📱 Или открой приложение — все песни и плеер:",
    },
    "app_open": {
        "ro": "📱 Apasă ca să deschizi aplicația:",
        "en": "📱 Tap to open the app:",
        "ru": "📱 Нажми, чтобы открыть приложение:",
    },
    "app_off": {
        "ro": "⚠️ Aplicația nu e pornită acum.",
        "en": "⚠️ The app isn't running right now.",
        "ru": "⚠️ Приложение сейчас не запущено.",
    },
    "help": {
        "ro": (
            "🎵 <b>Salut!</b> Trimite-mi un link (YouTube, YouTube Music, SoundCloud etc.) "
            "și îți trimit melodia ca MP3.\n\n"
            "• Playlist YouTube / SoundCloud → descarc pe rând primele 25 de melodii\n"
            "• Playlist sau album Spotify, Apple Music, Yandex Music, Deezer → îl import ca playlist în aplicație\n"
            "• Scrie un nume (fără link) → caut în melodiile salvate, chiar dacă e scris greșit\n"
            "• Trimite sau dă forward la un MP3 → îl salvez în bibliotecă\n"
            "• Trimite un mesaj vocal / video cu muzica pe fundal → recunosc piesa (ca Shazam)\n"
            "• În orice chat scrie @{bot} și un nume → trimiți melodia direct de acolo\n\n"
            "☰ <b>Toate comenzile</b> sunt în butonul <b>Menu</b> de lângă câmpul de scris: 🎵 playerul, "
            "🕘 ultimele melodii, 🔎 căutare, 🎲 o melodie aleatorie, 👤 profil, 🌐 limba, 👥 invită, 🐞 bug, 💡 idee."
        ),
        "en": (
            "🎵 <b>Hi!</b> Send me a link (YouTube, YouTube Music, SoundCloud, etc.) "
            "and I'll send you the song as an MP3.\n\n"
            "• YouTube / SoundCloud playlist → I download the first 25 songs one by one\n"
            "• Spotify, Apple Music, Yandex Music, Deezer playlist or album → I import it as a playlist in the app\n"
            "• Type a name (no link) → I search your saved songs, even with typos\n"
            "• Send or forward an MP3 → I save it to the library\n"
            "• Send a voice / video message with music playing → I recognize the song (like Shazam)\n"
            "• In any chat, type @{bot} and a name → send the song right from there\n\n"
            "☰ <b>Every command</b> is in the <b>Menu</b> button next to the text field: 🎵 the player, "
            "🕘 recent songs, 🔎 search, 🎲 a random song, 👤 profile, 🌐 language, 👥 invite, 🐞 bug, 💡 idea."
        ),
        "ru": (
            "🎵 <b>Привет!</b> Пришли мне ссылку (YouTube, YouTube Music, SoundCloud и т. д.), "
            "и я отправлю тебе песню в MP3.\n\n"
            "• Плейлист YouTube / SoundCloud → скачаю по очереди первые 25 песен\n"
            "• Плейлист или альбом Spotify, Apple Music, Яндекс Музыки, Deezer → импортирую как плейлист в приложении\n"
            "• Напиши название (без ссылки) → поищу среди сохранённых песен, даже с ошибками\n"
            "• Пришли или перешли MP3 → сохраню его в библиотеку\n"
            "• Пришли голосовое / видео с музыкой → узнаю песню (как Shazam)\n"
            "• В любом чате напиши @{bot} и название → отправишь песню прямо оттуда\n\n"
            "☰ <b>Все команды</b> — в кнопке <b>Меню</b> рядом с полем ввода: 🎵 плеер, "
            "🕘 последние песни, 🔎 поиск, 🎲 случайная песня, 👤 профиль, 🌐 язык, 👥 пригласить, 🐞 ошибка, 💡 идея."
        ),
    },
    # ------------------------------------------------------------ comenzi
    "search_prompt": {
        "ro": "🔎 Scrie numele melodiei sau al artistului (merge și scris greșit), de exemplu: <code>bohemain rapsody</code>",
        "en": "🔎 Type a song or artist name (typos are fine), e.g. <code>bohemain rapsody</code>",
        "ru": "🔎 Напиши название песни или исполнителя (можно с ошибками), например: <code>bohemain rapsody</code>",
    },
    "history_title": {
        "ro": "🕘 <b>Ultimele melodii</b> — apasă ca s-o reasculți:",
        "en": "🕘 <b>Recent songs</b> — tap one to listen again:",
        "ru": "🕘 <b>Последние песни</b> — нажми, чтобы послушать снова:",
    },
    "library_empty": {
        "ro": "📭 Încă nu ai nicio melodie salvată. Trimite-mi un link!",
        "en": "📭 No saved songs yet. Send me a link!",
        "ru": "📭 Сохранённых песен пока нет. Пришли мне ссылку!",
    },
    "search_none": {
        "ro": "🔎 N-am găsit nimic pentru „{q}”. Încearcă alt nume sau trimite-mi un link.",
        "en": "🔎 Nothing found for “{q}”. Try another name or send me a link.",
        "ru": "🔎 Ничего не нашёл по запросу «{q}». Попробуй другое название или пришли ссылку.",
    },
    "search_legend": {
        "ro": "🎵 — în biblioteca ta · 🌐 — de pe YouTube (apasă și o descarc)",
        "en": "🎵 — in your library · 🌐 — from YouTube (tap and I'll download it)",
        "ru": "🎵 — в твоей библиотеке · 🌐 — с YouTube (нажми, и я скачаю)",
    },
    "search_results": {
        "ro": "🔎 Rezultate pentru „{q}”:",
        "en": "🔎 Results for “{q}”:",
        "ru": "🔎 Результаты по запросу «{q}»:",
    },
    "resend_fail": {
        "ro": "⚠️ N-am putut retrimite melodia. Trimite-mi din nou linkul ei.",
        "en": "⚠️ Couldn't resend this song. Please send me its link again.",
        "ru": "⚠️ Не удалось переслать песню. Пришли её ссылку ещё раз.",
    },
    "delete_forbidden": {
        "ro": "🔒 Poți șterge doar melodiile adăugate de tine.",
        "en": "🔒 You can only delete songs you added yourself.",
        "ru": "🔒 Удалять можно только песни, которые добавил ты.",
    },
    "song_missing": {
        "ro": "Melodia nu mai există în bază.",
        "en": "This song is no longer saved.",
        "ru": "Этой песни больше нет в базе.",
    },
    "unknown_cmd": {
        "ro": "🤔 Nu cunosc comanda asta. Folosește meniul de jos.",
        "en": "🤔 I don't know that command. Use the menu below.",
        "ru": "🤔 Не знаю такой команды. Воспользуйся меню внизу.",
    },
    "send_link": {
        "ro": "🔗 Trimite-mi un link către o melodie sau un playlist.",
        "en": "🔗 Send me a link to a song or a playlist.",
        "ru": "🔗 Пришли ссылку на песню или плейлист.",
    },
    "your_id": {
        "ro": "ID-ul tău de Telegram este: <code>{id}</code>",
        "en": "Your Telegram ID is: <code>{id}</code>",
        "ru": "Твой Telegram ID: <code>{id}</code>",
    },
    "profile": {
        "ro": (
            "👤 <b>Profil</b>\n\n"
            "<b>Nume:</b> {name}\n"
            "<b>ID:</b> <code>{id}</code>\n"
            "<b>Limbă:</b> {language}\n"
            "<b>Melodii adăugate de tine:</b> {added}\n"
            "<b>Total în bibliotecă:</b> {total}\n"
            "<b>Folosești botul din:</b> {since}\n\n"
            "Alege altă limbă:"
        ),
        "en": (
            "👤 <b>Profile</b>\n\n"
            "<b>Name:</b> {name}\n"
            "<b>ID:</b> <code>{id}</code>\n"
            "<b>Language:</b> {language}\n"
            "<b>Songs you added:</b> {added}\n"
            "<b>Library total:</b> {total}\n"
            "<b>Using the bot since:</b> {since}\n\n"
            "Change language:"
        ),
        "ru": (
            "👤 <b>Профиль</b>\n\n"
            "<b>Имя:</b> {name}\n"
            "<b>ID:</b> <code>{id}</code>\n"
            "<b>Язык:</b> {language}\n"
            "<b>Добавлено тобой:</b> {added}\n"
            "<b>Всего в библиотеке:</b> {total}\n"
            "<b>Пользуешься ботом с:</b> {since}\n\n"
            "Сменить язык:"
        ),
    },
    # ------------------------------------------------------------ descărcare
    "status": {"ro": "⏳ Se descarcă…", "en": "⏳ Downloading…", "ru": "⏳ Скачиваю…"},
    "playlist_note": {
        "ro": "(are {all} melodii, iau doar primele {n})",
        "en": "(it has {all} songs, taking only the first {n})",
        "ru": "(в нём {all} песен, беру только первые {n})",
    },
    "playlist_done": {
        "ro": "✅ Playlist gata: {sent}/{total} melodii trimise.",
        "en": "✅ Playlist done: {sent}/{total} songs sent.",
        "ru": "✅ Плейлист готов: отправлено {sent} из {total}.",
    },
    "err_unexpected": {
        "ro": "❌ A apărut o eroare neașteptată. Încearcă din nou.",
        "en": "❌ Something went wrong. Please try again.",
        "ru": "❌ Произошла непредвиденная ошибка. Попробуй ещё раз.",
    },
    "err_upload": {
        "ro": "📤 N-am putut trimite melodia pe Telegram: {error}",
        "en": "📤 Couldn't send the song via Telegram: {error}",
        "ru": "📤 Не удалось отправить песню в Telegram: {error}",
    },
    "err_age": {
        "ro": "🔞 Videoclipul are restricție de vârstă și nu poate fi descărcat fără cont.\n"
              "Poți pune un fișier cookies.txt în .env (COOKIES_FILE) ca să meargă.",
        "en": "🔞 This video is age-restricted and can't be downloaded without an account.\n"
              "You can set a cookies.txt file in .env (COOKIES_FILE) to make it work.",
        "ru": "🔞 У видео возрастное ограничение, без аккаунта его не скачать.\n"
              "Можно указать файл cookies.txt в .env (COOKIES_FILE).",
    },
    "err_bot": {
        "ro": "🤖 YouTube cere confirmarea că nu ești robot. Încearcă mai târziu sau configurează COOKIES_FILE în .env.",
        "en": "🤖 YouTube wants to confirm you're not a robot. Try again later or set COOKIES_FILE in .env.",
        "ru": "🤖 YouTube просит подтвердить, что ты не робот. Попробуй позже или укажи COOKIES_FILE в .env.",
    },
    "err_private": {
        "ro": "🔒 Videoclipul e privat, nu am acces la el.",
        "en": "🔒 This video is private, I can't access it.",
        "ru": "🔒 Видео приватное, у меня нет к нему доступа.",
    },
    "err_private_url": {
        "ro": "🚫 Linkul duce către o adresă din rețeaua locală; nu deschid astfel de linkuri.",
        "en": "🚫 This link points to a local / private network address; I don't open such links.",
        "ru": "🚫 Ссылка ведёт на адрес в локальной сети; такие ссылки я не открываю.",
    },
    "err_geo": {
        "ro": "🌍 Melodia nu e disponibilă în țara ta.",
        "en": "🌍 This song isn't available in your country.",
        "ru": "🌍 Песня недоступна в твоей стране.",
    },
    "err_invalid": {
        "ro": "🔗 Linkul nu pare valid sau site-ul nu e suportat. Verifică-l și încearcă din nou.",
        "en": "🔗 The link doesn't look valid or the site isn't supported. Check it and try again.",
        "ru": "🔗 Ссылка некорректна или сайт не поддерживается. Проверь её и попробуй снова.",
    },
    "err_unavailable": {
        "ro": "🚫 Melodia nu (mai) e disponibilă la acest link.",
        "en": "🚫 The song isn't available (anymore) at this link.",
        "ru": "🚫 Песня по этой ссылке недоступна (или удалена).",
    },
    "err_live": {
        "ro": "📡 Transmisiunile live / premierele nu pot fi descărcate.",
        "en": "📡 Live streams and premieres can't be downloaded.",
        "ru": "📡 Трансляции и премьеры скачать нельзя.",
    },
    "err_network": {
        "ro": "📶 Problemă de conexiune. Încearcă din nou peste puțin timp.",
        "en": "📶 Connection problem. Try again in a moment.",
        "ru": "📶 Проблема с соединением. Попробуй чуть позже.",
    },
    "err_generic": {
        "ro": "❌ N-am reușit să descarc melodia. Verifică linkul și încearcă din nou.",
        "en": "❌ Couldn't download the song. Check the link and try again.",
        "ru": "❌ Не удалось скачать песню. Проверь ссылку и попробуй снова.",
    },
    "err_nothing": {
        "ro": "❌ N-am găsit nimic la linkul ăsta.",
        "en": "❌ Found nothing at this link.",
        "ru": "❌ По этой ссылке ничего не найдено.",
    },
    "err_playlist_empty": {
        "ro": "📭 Playlistul e gol sau nu am acces la melodiile din el.",
        "en": "📭 The playlist is empty or I can't access its songs.",
        "ru": "📭 Плейлист пуст или у меня нет доступа к песням.",
    },
    "err_no_audio": {
        "ro": "❌ N-am găsit niciun fișier audio la linkul ăsta.",
        "en": "❌ No audio found at this link.",
        "ru": "❌ По этой ссылке не найдено аудио.",
    },
    "err_ffmpeg": {
        "ro": "⚙️ Nu găsesc ffmpeg pe server. Instalează-l sau setează FFMPEG_PATH.",
        "en": "⚙️ ffmpeg wasn't found on the server. Install it or set FFMPEG_PATH.",
        "ru": "⚙️ На сервере не найден ffmpeg. Установи его или укажи FFMPEG_PATH.",
    },
    "err_convert": {
        "ro": "⚙️ Conversia în MP3 a eșuat pentru melodia asta.",
        "en": "⚙️ MP3 conversion failed for this song.",
        "ru": "⚙️ Не удалось конвертировать эту песню в MP3.",
    },
    "err_too_big": {
        "ro": "📦 „{name}” e prea mare pentru Telegram: chiar și la {kbps} kbps ar avea {size} MB, iar limita e 50 MB.",
        "en": "📦 “{name}” is too big for Telegram: even at {kbps} kbps it would be {size} MB, and the limit is 50 MB.",
        "ru": "📦 «{name}» слишком большая для Telegram: даже при {kbps} кбит/с — {size} МБ, а лимит 50 МБ.",
    },
    # ------------------------------------------------------------ import
    "import_reading": {
        "ro": "🔎 Citesc lista de piese…",
        "en": "🔎 Reading the track list…",
        "ru": "🔎 Читаю список треков…",
    },
    "import_progress": {
        "ro": "⤓ Import „{name}” din {platform}\n{done}/{total} · ✅ {ok} · ❌ {fail}{note}\n\n"
              "Piesele se caută pe YouTube și se adaugă în playlist.",
        "en": "⤓ Importing “{name}” from {platform}\n{done}/{total} · ✅ {ok} · ❌ {fail}{note}\n\n"
              "Tracks are matched on YouTube and added to the playlist.",
        "ru": "⤓ Импорт «{name}» из {platform}\n{done}/{total} · ✅ {ok} · ❌ {fail}{note}\n\n"
              "Треки ищутся на YouTube и добавляются в плейлист.",
    },
    "import_limit": {
        "ro": "\n(are {all} piese, import primele {n})",
        "en": "\n(it has {all} tracks, importing the first {n})",
        "ru": "\n(в нём {all} треков, импортирую первые {n})",
    },
    "import_done": {
        "ro": "✅ Gata! „{name}” a fost importat din {platform}: {ok} din {total} piese.\n"
              "Îl găsești în aplicație → 📚 Playlisturi.",
        "en": "✅ Done! “{name}” was imported from {platform}: {ok} of {total} tracks.\n"
              "Find it in the app → 📚 Playlists.",
        "ru": "✅ Готово! «{name}» импортирован из {platform}: {ok} из {total} треков.\n"
              "Он в приложении → 📚 Плейлисты.",
    },
    "import_missing": {
        "ro": "\n\n❌ Nu le-am găsit:\n{list}",
        "en": "\n\n❌ Couldn't find:\n{list}",
        "ru": "\n\n❌ Не нашёл:\n{list}",
    },
    "import_failed": {
        "ro": "❌ N-am putut citi lista. Verifică să fie publică și linkul să fie corect.",
        "en": "❌ Couldn't read the list. Make sure it's public and the link is correct.",
        "ru": "❌ Не удалось прочитать список. Проверь, что он публичный и ссылка верная.",
    },
    "import_empty": {
        "ro": "📭 Lista e goală.",
        "en": "📭 The list is empty.",
        "ru": "📭 Список пуст.",
    },
    "import_unsupported": {
        "ro": "🔗 Linkul ăsta nu e un playlist, album sau piesă pe care s-o pot importa.",
        "en": "🔗 This link isn't a playlist, album or track I can import.",
        "ru": "🔗 Эта ссылка не плейлист, альбом или трек, которые я могу импортировать.",
    },
    "import_stop_btn": {"ro": "⏹ Oprește", "en": "⏹ Stop", "ru": "⏹ Остановить"},
    "import_stopping": {
        "ro": "⏹ Se oprește după piesa curentă…",
        "en": "⏹ Stopping after the current track…",
        "ru": "⏹ Останавливаю после текущего трека…",
    },
    "import_stopped": {
        "ro": "⏹ Import oprit. În „{name}” au intrat {ok} piese (am trecut prin {done} din {total}).\n"
              "Îl găsești în aplicație → 📚 Playlisturi.",
        "en": "⏹ Import stopped. {ok} tracks were added to “{name}” ({done} of {total} processed).\n"
              "Find it in the app → 📚 Playlists.",
        "ru": "⏹ Импорт остановлен. В «{name}» добавлено {ok} треков (обработано {done} из {total}).\n"
              "Он в приложении → 📚 Плейлисты.",
    },
    "import_not_running": {
        "ro": "Importul ăsta s-a terminat deja.",
        "en": "This import has already finished.",
        "ru": "Этот импорт уже завершён.",
    },
    # ------------------------------------------------------------ fișiere audio trimise direct
    "file_saved": {
        "ro": "✅ Am salvat „{name}” în bibliotecă.",
        "en": "✅ Saved “{name}” to the library.",
        "ru": "✅ Сохранил «{name}» в библиотеку.",
    },
    "file_exists": {
        "ro": "👌 „{name}” e deja în bibliotecă.",
        "en": "👌 “{name}” is already in the library.",
        "ru": "👌 «{name}» уже есть в библиотеке.",
    },
    "file_too_big": {
        "ro": "📦 Fișierul e trimis ca document și are peste 20 MB, așa că nu-l pot prelua. "
              "Trimite-l ca muzică (nu „ca fișier”) și îl salvez direct.",
        "en": "📦 This file was sent as a document and is over 20 MB, so I can't take it. "
              "Send it as music (not “as file”) and I'll save it right away.",
        "ru": "📦 Файл отправлен документом и весит больше 20 МБ, поэтому я не могу его взять. "
              "Отправь его как музыку (не «как файл»), и я сразу сохраню.",
    },
    "file_not_audio": {
        "ro": "⚠️ Telegram nu acceptă formatul ăsta ca melodie. Trimite un MP3 sau M4A.",
        "en": "⚠️ Telegram doesn't accept this format as a song. Send an MP3 or M4A.",
        "ru": "⚠️ Telegram не принимает этот формат как песню. Пришли MP3 или M4A.",
    },
    "import_not_found": {
        "ro": "🔎 N-am găsit „{name}” pe YouTube.",
        "en": "🔎 Couldn't find “{name}” on YouTube.",
        "ru": "🔎 Не нашёл «{name}» на YouTube.",
    },
    # ------------------------------------------------------------ recunoaștere (Shazam)
    "shazam_listening": {"ro": "🎧 Ascult…", "en": "🎧 Listening…", "ru": "🎧 Слушаю…"},
    "shazam_found": {
        "ro": "🎧 Am recunoscut: <b>{title}</b> — {artist}\nAlege ce descarc:",
        "en": "🎧 Recognized: <b>{title}</b> — {artist}\nPick what to download:",
        "ru": "🎧 Распознал: <b>{title}</b> — {artist}\nВыбери, что скачать:",
    },
    "shazam_found_nothing": {
        "ro": "🎧 Am recunoscut: <b>{title}</b> — {artist}, dar n-am găsit-o pe YouTube.",
        "en": "🎧 Recognized: <b>{title}</b> — {artist}, but I couldn't find it on YouTube.",
        "ru": "🎧 Распознал: <b>{title}</b> — {artist}, но не нашёл на YouTube.",
    },
    "shazam_none": {
        "ro": "🤷 N-am recunoscut piesa. Încearcă mai aproape de difuzor, 10–15 secunde, cu cât mai puțin zgomot.",
        "en": "🤷 I couldn't recognize the song. Try 10–15 seconds closer to the speaker, with less noise.",
        "ru": "🤷 Не узнал песню. Попробуй 10–15 секунд ближе к динамику и с меньшим шумом.",
    },
    "shazam_too_big": {
        "ro": "📦 Fișierul are peste 20 MB și nu-l pot lua de pe Telegram. Trimite o bucată mai scurtă.",
        "en": "📦 The file is over 20 MB and I can't get it from Telegram. Send a shorter piece.",
        "ru": "📦 Файл больше 20 МБ, я не могу его получить из Telegram. Пришли кусок покороче.",
    },
    "shazam_failed": {
        "ro": "⚠️ Recunoașterea nu merge acum. Încearcă din nou peste puțin timp.",
        "en": "⚠️ Recognition isn't working right now. Try again in a moment.",
        "ru": "⚠️ Распознавание сейчас не работает. Попробуй чуть позже.",
    },
    # ------------------------------------------------------------ rezumat lunar
    "recap": {
        "ro": "📊 <b>Luna ta pe muzică: {month} {year}</b>\n🎧 {plays} ascultări\n\n"
              "<b>Top piese</b>\n{songs}\n\n<b>Top artiști</b>\n{artists}",
        "en": "📊 <b>Your month in music: {month} {year}</b>\n🎧 {plays} plays\n\n"
              "<b>Top songs</b>\n{songs}\n\n<b>Top artists</b>\n{artists}",
        "ru": "📊 <b>Твой месяц в музыке: {month} {year}</b>\n🎧 Прослушиваний: {plays}\n\n"
              "<b>Топ песен</b>\n{songs}\n\n<b>Топ исполнителей</b>\n{artists}",
    },
    "recap_year": {
        "ro": "🎉 <b>Anul tău pe muzică: {year}</b>\n🎧 {plays} ascultări · ⏱ {minutes} minute\n"
              "🎵 {songs_n} piese · 🎤 {artists_n} artiști\n📅 Cea mai activă lună: {best_month}\n\n"
              "<b>Top piese</b>\n{songs}\n\n<b>Top artiști</b>\n{artists}\n\nMai multe în aplicație → 📊 Statistici",
        "en": "🎉 <b>Your year in music: {year}</b>\n🎧 {plays} plays · ⏱ {minutes} minutes\n"
              "🎵 {songs_n} songs · 🎤 {artists_n} artists\n📅 Most active month: {best_month}\n\n"
              "<b>Top songs</b>\n{songs}\n\n<b>Top artists</b>\n{artists}\n\nMore in the app → 📊 Statistics",
        "ru": "🎉 <b>Твой год в музыке: {year}</b>\n🎧 Прослушиваний: {plays} · ⏱ минут: {minutes}\n"
              "🎵 Песен: {songs_n} · 🎤 исполнителей: {artists_n}\n📅 Самый активный месяц: {best_month}\n\n"
              "<b>Топ песен</b>\n{songs}\n\n<b>Топ исполнителей</b>\n{artists}\n\nБольше в приложении → 📊 Статистика",
    },
    # ------------------------------------------------------------ sincronizare playlisturi importate
    "sync_added": {
        "ro": "🔄 „{name}”: am adăugat {n} piese noi din sursă.",
        "en": "🔄 “{name}”: added {n} new tracks from the source.",
        "ru": "🔄 «{name}»: добавил новых треков из источника: {n}.",
    },
    # ------------------------------------------------------------ playlist distribuit
    "shared_pl": {
        "ro": "📚 <b>{name}</b>\nde {owner} · {count} piese\n\nApasă ca să-l deschizi în aplicație:",
        "en": "📚 <b>{name}</b>\nby {owner} · {count} tracks\n\nTap to open it in the app:",
        "ru": "📚 <b>{name}</b>\nот {owner} · треков: {count}\n\nНажми, чтобы открыть в приложении:",
    },
    "shared_pl_open": {"ro": "🎵 Deschide playlistul", "en": "🎵 Open playlist", "ru": "🎵 Открыть плейлист"},
    "shared_pl_missing": {
        "ro": "🔒 Playlistul nu mai există sau e privat.",
        "en": "🔒 This playlist no longer exists or is private.",
        "ru": "🔒 Этого плейлиста больше нет, или он приватный.",
    },
    # ------------------------------------------------------------ întreținere (pentru admini)
    "ytdlp_update": {
        "ro": "🆕 A apărut o versiune nouă de yt-dlp: <b>{latest}</b> (acum e instalată {current}).\n"
              "Apasă butonul de mai jos (sau trimite /update): botul o instalează, rulează testele "
              "și se repornește.",
        "en": "🆕 A new yt-dlp version is out: <b>{latest}</b> (installed: {current}).\n"
              "Tap the button below (or send /update): the bot installs it, runs the tests and restarts.",
        "ru": "🆕 Вышла новая версия yt-dlp: <b>{latest}</b> (установлена {current}).\n"
              "Нажми кнопку ниже (или отправь /update): бот установит её, прогонит тесты и перезапустится.",
    },
    "update_btn": {"ro": "⬆️ Actualizează acum", "en": "⬆️ Update now", "ru": "⬆️ Обновить сейчас"},
    "update_start": {
        "ro": "⏳ Actualizez yt-dlp (acum {current})…",
        "en": "⏳ Updating yt-dlp (currently {current})…",
        "ru": "⏳ Обновляю yt-dlp (сейчас {current})…",
    },
    "update_step_tests": {
        "ro": "🧪 yt-dlp {old} → {new} instalat. Rulez testele…",
        "en": "🧪 yt-dlp {old} → {new} installed. Running the tests…",
        "ru": "🧪 yt-dlp {old} → {new} установлен. Запускаю тесты…",
    },
    "update_uptodate": {
        "ro": "✅ yt-dlp e deja la zi ({current}). Nu repornesc nimic.",
        "en": "✅ yt-dlp is already up to date ({current}). Nothing to restart.",
        "ru": "✅ yt-dlp уже свежий ({current}). Перезапуск не нужен.",
    },
    "update_no_tests": {
        "ro": "⚠️ pytest nu e instalat, așa că testele au fost sărite "
              "(instalează-l cu <code>pip install -r requirements-dev.txt</code>).",
        "en": "⚠️ pytest is not installed, so the tests were skipped "
              "(install it with <code>pip install -r requirements-dev.txt</code>).",
        "ru": "⚠️ pytest не установлен, тесты пропущены "
              "(установи: <code>pip install -r requirements-dev.txt</code>).",
    },
    "update_failed": {
        "ro": "❌ Actualizarea a eșuat la pasul <b>{step}</b>. Botul NU a fost repornit.\n<pre>{output}</pre>",
        "en": "❌ The update failed at step <b>{step}</b>. The bot was NOT restarted.\n<pre>{output}</pre>",
        "ru": "❌ Обновление упало на шаге <b>{step}</b>. Бот НЕ перезапущен.\n<pre>{output}</pre>",
    },
    "update_rolled_back": {
        "ro": "↩️ Am revenit la yt-dlp {old}.",
        "en": "↩️ Rolled back to yt-dlp {old}.",
        "ru": "↩️ Вернул yt-dlp {old}.",
    },
    "update_rollback_failed": {
        "ro": "⚠️ Nu am reușit să revin la yt-dlp {old} — verifică botul pe server.",
        "en": "⚠️ Could not roll back to yt-dlp {old} — check the bot on the server.",
        "ru": "⚠️ Не удалось вернуть yt-dlp {old} — проверь бота на сервере.",
    },
    "update_wait_imports": {
        "ro": "⏸ Aștept să se termine {count} import(uri) de playlist înainte de repornire…",
        "en": "⏸ Waiting for {count} playlist import(s) to finish before restarting…",
        "ru": "⏸ Жду завершения импорта плейлистов ({count}) перед перезапуском…",
    },
    "update_restarting": {
        "ro": "🔄 Testele au trecut. Repornesc botul cu yt-dlp {new}…",
        "en": "🔄 Tests passed. Restarting the bot with yt-dlp {new}…",
        "ru": "🔄 Тесты прошли. Перезапускаю бота с yt-dlp {new}…",
    },
    "update_done": {
        "ro": "✅ Botul a repornit. yt-dlp {old} → {new}.",
        "en": "✅ The bot restarted. yt-dlp {old} → {new}.",
        "ru": "✅ Бот перезапущен. yt-dlp {old} → {new}.",
    },
    "update_busy": {
        "ro": "⏳ O actualizare rulează deja.",
        "en": "⏳ An update is already running.",
        "ru": "⏳ Обновление уже идёт.",
    },
    # ------------------------------------------------------------ acces aprobat din Telegram
    "access_requested": {
        "ro": "👋 Botul e privat. Am trimis adminilor o cerere de acces pentru tine — "
              "îți scriu aici când o aprobă.\nID-ul tău: <code>{id}</code>",
        "en": "👋 This bot is private. I sent the admins an access request for you — "
              "I'll write here once it's approved.\nYour ID: <code>{id}</code>",
        "ru": "👋 Бот приватный. Я отправил админам запрос на доступ — "
              "напишу сюда, когда его одобрят.\nТвой ID: <code>{id}</code>",
    },
    "access_pending": {
        "ro": "⏳ Cererea ta de acces așteaptă aprobarea adminului.\nID-ul tău: <code>{id}</code>",
        "en": "⏳ Your access request is waiting for the admin.\nYour ID: <code>{id}</code>",
        "ru": "⏳ Запрос на доступ ждёт одобрения админа.\nТвой ID: <code>{id}</code>",
    },
    "access_request": {
        "ro": "🙋 Cerere de acces nouă:\n<b>{name}</b> {username}\nID: <code>{id}</code>",
        "en": "🙋 New access request:\n<b>{name}</b> {username}\nID: <code>{id}</code>",
        "ru": "🙋 Новый запрос на доступ:\n<b>{name}</b> {username}\nID: <code>{id}</code>",
    },
    "access_joined": {
        "ro": "🆕 Utilizator nou (acces automat):\n<b>{name}</b> {username}\nID: <code>{id}</code>\n"
              "Îl poți scoate cu /remove {id}",
        "en": "🆕 New user (automatic access):\n<b>{name}</b> {username}\nID: <code>{id}</code>\n"
              "You can remove them with /remove {id}",
        "ru": "🆕 Новый пользователь (доступ автоматически):\n<b>{name}</b> {username}\nID: <code>{id}</code>\n"
              "Убрать: /remove {id}",
    },
    "access_via_github": {"ro": "🐙 A venit prin linkul de pe GitHub", "en": "🐙 Came via the GitHub link",
                          "ru": "🐙 Пришёл(а) по ссылке с GitHub"},
    "access_invited_by": {"ro": "👥 Invitat de: {inviter}", "en": "👥 Invited by: {inviter}",
                          "ru": "👥 Пригласил(а): {inviter}"},
    # ------------------------------------------------------------ ascultare în fundal (coada trimisă în chat)
    "bgq_start": {
        "ro": "🎧 <b>Ascultă în fundal</b>: îți trimit {n} piese aici, în ordinea din coadă.\n"
              "Apasă pe prima — Telegram le cântă pe rând, și cu ecranul blocat sau în alte aplicații.",
        "en": "🎧 <b>Listen in the background</b>: sending {n} songs here, in queue order.\n"
              "Tap the first one — Telegram plays them one after another, even with the screen locked.",
        "ru": "🎧 <b>Слушать в фоне</b>: отправляю сюда {n} песен в порядке очереди.\n"
              "Нажми на первую — Telegram сыграет их подряд, даже с заблокированным экраном.",
    },
    "bgq_capped": {
        "ro": "(Coada e mai lungă — trimit primele {max}.)",
        "en": "(The queue is longer — sending the first {max}.)",
        "ru": "(Очередь длиннее — отправляю первые {max}.)",
    },
    "bgq_stop_btn": {"ro": "⏹ Oprește trimiterea", "en": "⏹ Stop sending", "ru": "⏹ Остановить отправку"},
    "bgq_done": {
        "ro": "✅ Gata: {sent} piese trimise (sărite: {skipped}).",
        "en": "✅ Done: {sent} songs sent (skipped: {skipped}).",
        "ru": "✅ Готово: отправлено {sent} (пропущено: {skipped}).",
    },
    "bgq_stopped": {
        "ro": "⏹ Trimitere oprită: {sent} piese trimise.",
        "en": "⏹ Sending stopped: {sent} songs sent.",
        "ru": "⏹ Отправка остановлена: отправлено {sent}.",
    },
    "bgq_nothing": {
        "ro": "Nu e nicio trimitere în curs.",
        "en": "Nothing is being sent right now.",
        "ru": "Сейчас ничего не отправляется.",
    },
    # ------------------------------------------------------------ invitații
    "invite_requested": {
        "ro": "🙌 {inviter} te-a invitat! Am trimis cererea adminului — îți scriu aici când o aprobă.\n"
              "ID-ul tău: <code>{id}</code>",
        "en": "🙌 {inviter} invited you! I sent the request to the admin — I'll write here once it's approved.\n"
              "Your ID: <code>{id}</code>",
        "ru": "🙌 {inviter} пригласил(а) тебя! Я отправил запрос админу — напишу сюда, когда его одобрят.\n"
              "Твой ID: <code>{id}</code>",
    },
    "invite_invalid": {
        "ro": "⚠️ Linkul de invitație nu mai e valabil (expirat, deja folosit sau anulat).",
        "en": "⚠️ This invite link is no longer valid (expired, already used or cancelled).",
        "ru": "⚠️ Ссылка-приглашение больше не действует (истекла, уже использована или отменена).",
    },
    "invite_used": {
        "ro": "👋 {name} a folosit invitația ta. Adminul trebuie să confirme accesul.",
        "en": "👋 {name} used your invite. The admin still has to confirm the access.",
        "ru": "👋 {name} воспользовался(-ась) твоим приглашением. Админ должен подтвердить доступ.",
    },
    "invite_approved": {
        "ro": "🎉 {name}, invitat de tine, a primit acces la bot.",
        "en": "🎉 {name}, whom you invited, now has access to the bot.",
        "ru": "🎉 {name}, которого(-ую) ты пригласил(а), получил(а) доступ к боту.",
    },
    "invite_link": {
        "ro": "👥 <b>Linkul tău de invitație</b> (o singură folosință, valabil {days} zile):\n{link}\n\n"
              "Prietenul tău va avea acces după confirmarea adminului.",
        "en": "👥 <b>Your invite link</b> (single use, valid for {days} days):\n{link}\n\n"
              "Your friend gets access once the admin confirms.",
        "ru": "👥 <b>Твоя ссылка-приглашение</b> (одноразовая, действует {days} дн.):\n{link}\n\n"
              "Друг получит доступ после подтверждения админа.",
    },
    "invite_link_open": {
        "ro": "👥 <b>Linkul tău de invitație</b> (o singură folosință, valabil {days} zile):\n{link}\n\n"
              "Prietenul tău intră direct, fără aprobare — și afli când a intrat.",
        "en": "👥 <b>Your invite link</b> (single use, valid for {days} days):\n{link}\n\n"
              "Your friend gets in right away, no approval needed — and you'll know when they join.",
        "ru": "👥 <b>Твоя ссылка-приглашение</b> (одноразовая, действует {days} дн.):\n{link}\n\n"
              "Друг получит доступ сразу, без одобрения — и ты узнаешь, когда он зайдёт.",
    },
    "invite_limit": {
        "ro": "Ai deja {n} invitații active. Așteaptă să fie folosite sau anulează una din aplicație (Profil → Invită).",
        "en": "You already have {n} active invites. Wait until they're used or cancel one in the app (Profile → Invite).",
        "ru": "У тебя уже {n} активных приглашений. Дождись использования или отмени одно в приложении (Профиль → Пригласить).",
    },
    "invite_share_btn": {"ro": "📤 Trimite prietenului", "en": "📤 Send to a friend", "ru": "📤 Отправить другу"},
    "invite_share_text": {
        "ro": "Hai în botul meu de muzică 🎵",
        "en": "Join my music bot 🎵",
        "ru": "Залетай в мой музыкальный бот 🎵",
    },
    "access_btn_ok": {"ro": "✅ Aprobă", "en": "✅ Approve", "ru": "✅ Одобрить"},
    "access_btn_no": {"ro": "❌ Refuză", "en": "❌ Reject", "ru": "❌ Отклонить"},
    "access_ok_admin": {"ro": "✅ Aprobat de {admin}.", "en": "✅ Approved by {admin}.", "ru": "✅ Одобрено ({admin})."},
    "access_no_admin": {"ro": "❌ Refuzat de {admin}.", "en": "❌ Rejected by {admin}.", "ru": "❌ Отклонено ({admin})."},
    "access_decided": {
        "ro": "Cererea a fost deja decisă: {state}.",
        "en": "This request was already decided: {state}.",
        "ru": "Запрос уже обработан: {state}.",
    },
    "access_approved_user": {
        "ro": "🎉 Adminul ți-a aprobat accesul! Alege limba ca să începem.",
        "en": "🎉 The admin approved your access! Choose a language to get started.",
        "ru": "🎉 Админ одобрил доступ! Выбери язык, чтобы начать.",
    },
    "access_rejected_user": {
        "ro": "Cererea ta de acces nu a fost aprobată.",
        "en": "Your access request was not approved.",
        "ru": "Запрос на доступ не одобрен.",
    },
    "users_list": {
        "ro": "👥 <b>Utilizatori</b>\n\n<b>Din .env (permanent):</b>\n{env}\n\n<b>Aprobați:</b>\n{approved}"
              "\n\n<b>În așteptare:</b>\n{pending}\n\nScoate accesul: <code>/remove ID</code> · "
              "aprobă manual: <code>/allow ID</code>",
        "en": "👥 <b>Users</b>\n\n<b>From .env (permanent):</b>\n{env}\n\n<b>Approved:</b>\n{approved}"
              "\n\n<b>Pending:</b>\n{pending}\n\nRemove access: <code>/remove ID</code> · "
              "approve manually: <code>/allow ID</code>",
        "ru": "👥 <b>Пользователи</b>\n\n<b>Из .env (навсегда):</b>\n{env}\n\n<b>Одобрены:</b>\n{approved}"
              "\n\n<b>Ждут:</b>\n{pending}\n\nЗабрать доступ: <code>/remove ID</code> · "
              "одобрить вручную: <code>/allow ID</code>",
    },
    "users_invited_by": {"ro": "← invitat de {inviter}", "en": "← invited by {inviter}",
                         "ru": "← пригласил(а) {inviter}"},
    "admin_usage_id": {
        "ro": "Scrie și ID-ul, de ex. <code>/{cmd} 123456789</code>",
        "en": "Add the ID, e.g. <code>/{cmd} 123456789</code>",
        "ru": "Укажи ID, например <code>/{cmd} 123456789</code>",
    },
    "allow_ok": {"ro": "✅ {id} are acum acces.", "en": "✅ {id} now has access.", "ru": "✅ У {id} теперь есть доступ."},
    "allow_already": {"ro": "{id} are deja acces.", "en": "{id} already has access.", "ru": "У {id} уже есть доступ."},
    "remove_ok": {"ro": "🚫 Am scos accesul pentru {id}.", "en": "🚫 Access removed for {id}.",
                  "ru": "🚫 Доступ для {id} закрыт."},
    "remove_env": {
        "ro": "{id} e în ALLOWED_USER_IDS din .env și rămâne mereu permis. Scoate-l de acolo dacă vrei.",
        "en": "{id} is in ALLOWED_USER_IDS in .env and is always allowed. Remove it there if needed.",
        "ru": "{id} указан в ALLOWED_USER_IDS в .env и разрешён всегда. Убери его оттуда, если нужно.",
    },
    "remove_self": {"ro": "Nu îți poți scoate singur accesul.", "en": "You can't remove your own access.",
                    "ru": "Нельзя забрать доступ у самого себя."},
    "remove_none": {"ro": "{id} nu avea acces aprobat.", "en": "{id} had no approved access.",
                    "ru": "У {id} не было одобренного доступа."},
    # ------------------------------------------------------------ descrieri comenzi
    "cmd_start": {"ro": "🏠 Pornire", "en": "🏠 Start", "ru": "🏠 Старт"},
    "cmd_menu": {"ro": "ℹ️ Ajutor", "en": "ℹ️ Help", "ru": "ℹ️ Помощь"},
    "cmd_app": {"ro": "🎵 Deschide playerul", "en": "🎵 Open the player", "ru": "🎵 Открыть плеер"},
    "cmd_history": {"ro": "🕘 Ultimele melodii", "en": "🕘 Recent songs", "ru": "🕘 Последние песни"},
    "cmd_search": {"ro": "🔎 Caută", "en": "🔎 Search", "ru": "🔎 Поиск"},
    "cmd_random": {"ro": "🎲 Melodie aleatorie", "en": "🎲 Random song", "ru": "🎲 Случайная песня"},
    "cmd_profile": {"ro": "👤 Profil", "en": "👤 Profile", "ru": "👤 Профиль"},
    "cmd_language": {"ro": "🌐 Limba", "en": "🌐 Language", "ru": "🌐 Язык"},
    "cmd_invite": {"ro": "👥 Invită un prieten", "en": "👥 Invite a friend", "ru": "👥 Пригласить друга"},
    "cmd_users": {"ro": "Utilizatori și cereri (admin)", "en": "Users and requests (admin)",
                  "ru": "Пользователи и запросы (админ)"},
    "cmd_update": {"ro": "Actualizează yt-dlp și repornește (admin)", "en": "Update yt-dlp and restart (admin)",
                   "ru": "Обновить yt-dlp и перезапустить (админ)"},
    # ------------------------------------------------------------ bug-uri și propuneri
    "btn_bug": {"ro": "🐞 Bug", "en": "🐞 Bug", "ru": "🐞 Ошибка"},
    "btn_idea": {"ro": "💡 Idee", "en": "💡 Idea", "ru": "💡 Идея"},
    "fb_btn_done": {"ro": "✅ Gata", "en": "✅ Done", "ru": "✅ Готово"},
    "fb_btn_cancel": {"ro": "✖ Anulează", "en": "✖ Cancel", "ru": "✖ Отмена"},
    "fb_prompt": {
        "ro": "Ai găsit o problemă sau ai o idee? Scrie-ne — ajunge direct la admin.",
        "en": "Found a problem or have an idea? Tell us — it goes straight to the admin.",
        "ru": "Нашёл ошибку или есть идея? Напиши нам — это сразу придёт админу.",
    },
    "fb_bug_start": {
        "ro": ("🐞 <b>Raportează un bug</b>\n\nScrie-ne:\n• ce ai făcut (pașii)\n• ce te așteptai să se întâmple\n"
               "• ce s-a întâmplat de fapt\n• pe ce telefon (iPhone / Android) și unde (Telegram, Safari, Chrome)\n\n"
               "Poți trimite <b>text, poze, capturi de ecran, video</b> (o înregistrare a ecranului ajută cel mai mult) "
               "sau <b>mesaje vocale</b> — câte vrei. Când ai terminat, apasă <b>✅ Gata</b>."),
        "en": ("🐞 <b>Report a bug</b>\n\nTell us:\n• what you did (the steps)\n• what you expected\n"
               "• what actually happened\n• which phone (iPhone / Android) and where (Telegram, Safari, Chrome)\n\n"
               "You can send <b>text, photos, screenshots, videos</b> (a screen recording helps most) "
               "or <b>voice messages</b> — as many as you like. When you're done, tap <b>✅ Done</b>."),
        "ru": ("🐞 <b>Сообщить об ошибке</b>\n\nНапиши:\n• что ты делал(а) (по шагам)\n• что ожидал(а)\n"
               "• что произошло на самом деле\n• какой телефон (iPhone / Android) и где (Telegram, Safari, Chrome)\n\n"
               "Можно отправлять <b>текст, фото, скриншоты, видео</b> (запись экрана помогает больше всего) "
               "или <b>голосовые</b> — сколько угодно. Когда закончишь, нажми <b>✅ Готово</b>."),
    },
    "fb_idea_start": {
        "ro": ("💡 <b>Propune ceva</b>\n\nScrie ce ai vrea să adăugăm sau să schimbăm în bot sau în player. "
               "Poți trimite și poze sau mesaje vocale. Când ai terminat, apasă <b>✅ Gata</b>."),
        "en": ("💡 <b>Suggest something</b>\n\nWrite what you'd like us to add or change in the bot or the player. "
               "You can also send photos or voice messages. When you're done, tap <b>✅ Done</b>."),
        "ru": ("💡 <b>Предложить идею</b>\n\nНапиши, что добавить или изменить в боте или плеере. "
               "Можно отправить и фото или голосовые. Когда закончишь, нажми <b>✅ Готово</b>."),
    },
    "fb_got": {"ro": "✓ Primit. Mai trimite ce vrei sau apasă ✅ Gata.", "en": "✓ Got it. Send more or tap ✅ Done.",
               "ru": "✓ Получено. Отправь ещё или нажми ✅ Готово."},
    "fb_thanks_bug": {"ro": "🙏 Mulțumim! Raportul a ajuns la admin. Îți scriem dacă avem întrebări.",
                      "en": "🙏 Thank you! The report reached the admin. We'll write if we have questions.",
                      "ru": "🙏 Спасибо! Сообщение получено админом. Напишем, если будут вопросы."},
    "fb_thanks_idea": {"ro": "🙏 Mulțumim pentru idee! A ajuns la admin.", "en": "🙏 Thanks for the idea! It reached the admin.",
                       "ru": "🙏 Спасибо за идею! Она у админа."},
    "fb_cancelled": {"ro": "Anulat.", "en": "Cancelled.", "ru": "Отменено."},
    "fb_failed": {"ro": "Nu am putut trimite mesajul adminului acum. Încearcă puțin mai târziu.",
                  "en": "Couldn't deliver the message to the admin right now. Please try again later.",
                  "ru": "Сейчас не удалось отправить сообщение админу. Попробуй чуть позже."},
    "fb_admin_head_bug": {"ro": "🐞 <b>Bug</b> de la {name} · ID <code>{id}</code> · mesajul {n}",
                          "en": "🐞 <b>Bug</b> from {name} · ID <code>{id}</code> · message {n}",
                          "ru": "🐞 <b>Ошибка</b> от {name} · ID <code>{id}</code> · сообщение {n}"},
    "fb_admin_head_idea": {"ro": "💡 <b>Propunere</b> de la {name} · ID <code>{id}</code> · mesajul {n}",
                           "en": "💡 <b>Suggestion</b> from {name} · ID <code>{id}</code> · message {n}",
                           "ru": "💡 <b>Идея</b> от {name} · ID <code>{id}</code> · сообщение {n}"},
    "cmd_bug": {"ro": "🐞 Raportează un bug", "en": "🐞 Report a bug", "ru": "🐞 Сообщить об ошибке"},
    "cmd_idea": {"ro": "💡 Propune ceva", "en": "💡 Suggest something", "ru": "💡 Предложить идею"},
    # ------------------------------------------------------------ anunțul către toți (/anunt)
    "cmd_announce": {"ro": "Anunț către toți utilizatorii (admin)", "en": "Announcement to all users (admin)",
                     "ru": "Объявление всем пользователям (админ)"},
    "announce_text": {
        "ro": ("🔄 <b>Rezonance s-a actualizat!</b>\n\n"
               "🌐 <b>Adresă nouă pentru player:</b> <b>bot.silvrx.site</b>. Iconița veche de pe ecranul principal "
               "și linkurile salvate în browser <b>nu mai merg</b> — șterge-le.\n\n"
               "✅ <b>Ce faci o singură dată:</b> apasă <b>🎵 Player</b> jos → playerul se deschide în browser pe "
               "adresa nouă → pune-l din nou pe ecranul principal:\n"
               "• <b>iPhone:</b> în Safari → butonul Partajează (□↑) → „Adaugă pe ecranul principal” → „Adaugă”\n"
               "• <b>Android:</b> în player → Profil → <b>📲 Pune pe ecranul principal</b> → „Instalează”\n\n"
               "⌨️ <b>Butoanele de jos au revenit</b> în locul tastaturii: Istoric, Random, Caută, Profil, Player, "
               "Limba, Invită, Bug, Idee. Treci între butoane și tastatură cu iconița ⌨️ din câmpul de scris. "
               "<b>Menu</b> rămâne lista comenzilor.\n\n"
               "🆕 <b>Actualizări:</b> când apare o versiune nouă a playerului, primești un mesaj și un punct roșu pe "
               "<b>Profil</b> → apasă <b>🔄 Actualizează</b>. Muzica nu se oprește.\n\n"
               "🐞 Ceva nu merge? Apasă <b>🐞 Bug</b> (poți trimite poze sau video). 💡 O idee? Apasă <b>💡 Idee</b>. "
               "Sau /bug și /idee."),
        "en": ("🔄 <b>Rezonance has been updated!</b>\n\n"
               "🌐 <b>New player address:</b> <b>bot.silvrx.site</b>. The old home screen icon and links saved in "
               "your browser <b>no longer work</b> — delete them.\n\n"
               "✅ <b>Do this once:</b> tap <b>🎵 Player</b> at the bottom → the player opens in your browser on the "
               "new address → add it to your home screen again:\n"
               "• <b>iPhone:</b> in Safari → Share button (□↑) → “Add to Home Screen” → “Add”\n"
               "• <b>Android:</b> in the player → Profile → <b>📲 Add to home screen</b> → “Install”\n\n"
               "⌨️ <b>The bottom buttons are back</b> in place of the keyboard: History, Random, Search, Profile, "
               "Player, Language, Invite, Bug, Idea. Switch between buttons and keyboard with the ⌨️ icon in the text "
               "field. <b>Menu</b> is still the command list.\n\n"
               "🆕 <b>Updates:</b> when a new player version is out, you get a message and a red dot on "
               "<b>Profile</b> → tap <b>🔄 Update</b>. The music doesn't stop.\n\n"
               "🐞 Something broken? Tap <b>🐞 Bug</b> (photos and videos welcome). 💡 An idea? Tap <b>💡 Idea</b>. "
               "Or /bug and /idea."),
        "ru": ("🔄 <b>Rezonance обновился!</b>\n\n"
               "🌐 <b>Новый адрес плеера:</b> <b>bot.silvrx.site</b>. Старая иконка на главном экране и ссылки, "
               "сохранённые в браузере, <b>больше не работают</b> — удали их.\n\n"
               "✅ <b>Сделай один раз:</b> нажми <b>🎵 Плеер</b> внизу → плеер откроется в браузере по новому "
               "адресу → снова добавь его на главный экран:\n"
               "• <b>iPhone:</b> в Safari → «Поделиться» (□↑) → «На экран „Домой“» → «Добавить»\n"
               "• <b>Android:</b> в плеере → Профиль → <b>📲 На экран «Домой»</b> → «Установить»\n\n"
               "⌨️ <b>Кнопки внизу вернулись</b> вместо клавиатуры: История, Случайная, Поиск, Профиль, Плеер, "
               "Язык, Позвать, Ошибка, Идея. Переключайся между кнопками и клавиатурой значком ⌨️ в поле ввода. "
               "<b>Меню</b> — по-прежнему список команд.\n\n"
               "🆕 <b>Обновления:</b> когда выходит новая версия плеера, придёт сообщение и красная точка на "
               "<b>Профиле</b> → нажми <b>🔄 Обновить</b>. Музыка не остановится.\n\n"
               "🐞 Что-то не работает? Нажми <b>🐞 Ошибка</b> (можно фото или видео). 💡 Есть идея? Нажми "
               "<b>💡 Идея</b>. Или /bug и /idea."),
    },
    "announce_confirm": {"ro": "☝️ Așa arată anunțul (fiecare îl primește în limba lui). Îl trimit la <b>{n}</b> utilizatori?",
                         "en": "☝️ This is the announcement (everyone gets it in their language). Send it to <b>{n}</b> users?",
                         "ru": "☝️ Так выглядит объявление (каждый получит на своём языке). Отправить <b>{n}</b> пользователям?"},
    "announce_btn_send": {"ro": "📣 Trimite tuturor", "en": "📣 Send to everyone", "ru": "📣 Отправить всем"},
    "announce_sending": {"ro": "📣 Trimit… îți scriu când termin.", "en": "📣 Sending… I'll tell you when it's done.",
                         "ru": "📣 Отправляю… напишу, когда закончу."},
    "announce_done": {"ro": "📣 Anunț trimis: {ok} reușite, {fail} nereușite (au blocat botul sau contul nu mai există).",
                      "en": "📣 Announcement sent: {ok} delivered, {fail} failed (blocked the bot or account gone).",
                      "ru": "📣 Объявление отправлено: {ok} доставлено, {fail} не доставлено (бот заблокирован или аккаунт удалён)."},
}

# Numele comenzilor afișate în meniul Telegram, pe limbi (toate funcționează în orice limbă).
COMMAND_NAMES = {
    "ro": ["app", "istoric", "cauta", "random", "profil", "limba", "invita", "bug", "idee", "meniu", "start"],
    "en": ["app", "history", "search", "random", "profile", "language", "invite", "bug", "idea", "menu", "start"],
    "ru": ["app", "history", "search", "random", "profile", "language", "invite", "bug", "idea", "menu", "start"],
}
COMMAND_KEYS = ["cmd_app", "cmd_history", "cmd_search", "cmd_random", "cmd_profile", "cmd_language",
                "cmd_invite", "cmd_bug", "cmd_idea", "cmd_menu", "cmd_start"]


MONTHS = {
    "ro": ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
           "octombrie", "noiembrie", "decembrie"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"],
    "ru": ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь",
           "ноябрь", "декабрь"],
}


def month_name(lang: str | None, month: int) -> str:
    return (MONTHS.get(lang or DEFAULT_LANG) or MONTHS[DEFAULT_LANG])[month - 1]


def normalize_lang(code: str | None) -> str:
    """Limba din codul Telegram (ex. „ru-RU”), sau engleza dacă nu o avem."""
    code = (code or "").split("-")[0].lower()
    return code if code in LANGS else DEFAULT_LANG


def t(lang: str | None, key: str, **params) -> str:
    entry = TEXTS[key]
    text = entry.get(lang or DEFAULT_LANG) or entry[DEFAULT_LANG]
    return text.format(**params) if params else text


def all_variants(key: str) -> set[str]:
    """Toate traducerile unui text — pentru recunoașterea butoanelor din meniu în orice limbă."""
    return set(TEXTS[key].values())
