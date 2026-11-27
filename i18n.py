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
    "placeholder": {
        "ro": "Trimite un link sau scrie numele unei melodii…",
        "en": "Send a link or type a song name…",
        "ru": "Пришли ссылку или напиши название песни…",
    },
    "menu_btn": {"ro": "🎵 Muzică", "en": "🎵 Music", "ru": "🎵 Музыка"},
    "app_btn": {"ro": "🎵 Deschide aplicația", "en": "🎵 Open the app", "ru": "🎵 Открыть приложение"},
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
            "<b>Meniul de jos:</b>\n"
            "{btn_history} — ultimele 20 de melodii\n"
            "{btn_random} — o melodie aleatorie\n"
            "{btn_search} — caută în melodiile salvate\n"
            "{btn_profile} — profilul tău și limba\n"
            "{btn_help} — mesajul ăsta\n\n"
            "Merg și comenzile /istoric, /cauta &lt;text&gt;, /random, /profil, /limba, /app."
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
            "<b>Bottom menu:</b>\n"
            "{btn_history} — last 20 songs\n"
            "{btn_random} — a random song\n"
            "{btn_search} — search saved songs\n"
            "{btn_profile} — your profile and language\n"
            "{btn_help} — this message\n\n"
            "Commands work too: /history, /search &lt;text&gt;, /random, /profile, /language, /app."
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
            "<b>Меню внизу:</b>\n"
            "{btn_history} — последние 20 песен\n"
            "{btn_random} — случайная песня\n"
            "{btn_search} — поиск по сохранённым\n"
            "{btn_profile} — твой профиль и язык\n"
            "{btn_help} — это сообщение\n\n"
            "Команды тоже работают: /history, /search &lt;текст&gt;, /random, /profile, /language, /app."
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
            "<b>Limbă:</b> {lang}\n"
            "<b>Melodii adăugate de tine:</b> {added}\n"
            "<b>Total în bibliotecă:</b> {total}\n"
            "<b>Folosești botul din:</b> {since}\n\n"
            "Alege altă limbă:"
        ),
        "en": (
            "👤 <b>Profile</b>\n\n"
            "<b>Name:</b> {name}\n"
            "<b>ID:</b> <code>{id}</code>\n"
            "<b>Language:</b> {lang}\n"
            "<b>Songs you added:</b> {added}\n"
            "<b>Library total:</b> {total}\n"
            "<b>Using the bot since:</b> {since}\n\n"
            "Change language:"
        ),
        "ru": (
            "👤 <b>Профиль</b>\n\n"
            "<b>Имя:</b> {name}\n"
            "<b>ID:</b> <code>{id}</code>\n"
            "<b>Язык:</b> {lang}\n"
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
              "Dacă descărcările de pe YouTube încep să dea erori, actualizează cu:\n"
              "<code>.venv\\Scripts\\pip install -U \"yt-dlp[default]\"</code>\n"
              "apoi repornește botul.",
        "en": "🆕 A new yt-dlp version is out: <b>{latest}</b> (installed: {current}).\n"
              "If YouTube downloads start failing, update with:\n"
              "<code>.venv\\Scripts\\pip install -U \"yt-dlp[default]\"</code>\n"
              "then restart the bot.",
        "ru": "🆕 Вышла новая версия yt-dlp: <b>{latest}</b> (установлена {current}).\n"
              "Если загрузки с YouTube начнут падать, обнови командой:\n"
              "<code>.venv\\Scripts\\pip install -U \"yt-dlp[default]\"</code>\n"
              "и перезапусти бота.",
    },
    # ------------------------------------------------------------ descrieri comenzi
    "cmd_start": {"ro": "Instrucțiuni", "en": "Instructions", "ru": "Инструкция"},
    "cmd_menu": {"ro": "Arată meniul", "en": "Show the menu", "ru": "Показать меню"},
    "cmd_app": {"ro": "Deschide aplicația", "en": "Open the app", "ru": "Открыть приложение"},
    "cmd_history": {"ro": "Ultimele 20 de melodii", "en": "Last 20 songs", "ru": "Последние 20 песен"},
    "cmd_search": {"ro": "Caută în melodiile salvate", "en": "Search saved songs", "ru": "Поиск по сохранённым"},
    "cmd_random": {"ro": "O melodie aleatorie", "en": "A random song", "ru": "Случайная песня"},
    "cmd_profile": {"ro": "Profilul tău", "en": "Your profile", "ru": "Твой профиль"},
    "cmd_language": {"ro": "Schimbă limba", "en": "Change language", "ru": "Сменить язык"},
}

# Numele comenzilor afișate în meniul Telegram, pe limbi (toate funcționează în orice limbă).
COMMAND_NAMES = {
    "ro": ["start", "meniu", "app", "istoric", "cauta", "random", "profil", "limba"],
    "en": ["start", "menu", "app", "history", "search", "random", "profile", "language"],
    "ru": ["start", "menu", "app", "history", "search", "random", "profile", "language"],
}
COMMAND_KEYS = ["cmd_start", "cmd_menu", "cmd_app", "cmd_history", "cmd_search",
                "cmd_random", "cmd_profile", "cmd_language"]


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
