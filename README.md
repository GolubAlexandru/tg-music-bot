# Rezonance — bot de muzică pentru Telegram

[![Încearcă botul în Telegram](https://img.shields.io/badge/Telegram-@RezonanceAbot-26A5E4?logo=telegram&logoColor=white)](https://t.me/RezonanceAbot?start=github)

> **▶️ Încearcă-l:** [t.me/RezonanceAbot](https://t.me/RezonanceAbot?start=github) — intri direct, fără aprobare.
> Trimite un link de pe YouTube / SoundCloud / Spotify și primești melodia; din meniu deschizi playerul
> (Mini App) cu biblioteca, playlisturile și redarea în fundal.
>
> Python · aiogram 3 · aiohttp · SQLite · yt-dlp · ffmpeg · Docker · Caddy

Trimite-i un link (YouTube, YouTube Music, SoundCloud etc.) și primești melodia direct ca mesaj audio.

Formatul: dacă sursa e deja AAC (m4a) sau MP3, e doar reîmpachetată (`-c:a copy`, fără nicio pierdere);
altfel (opus/webm — cazul obișnuit pe YouTube) e convertită în MP3 192 kbps. Piesele lungi, care la
192 kbps ar trece de limita Telegram de 50 MB, primesc direct bitrate-ul cel mai mare care încape
(160 / 128 / 112 / 96 kbps), calculat din durată. Piesele care n-ar încăpea nici la 96 kbps (peste ~70 de
minute, ex. mixuri de ore) și transmisiunile live sunt refuzate **înainte** de descărcare, din metadate.

## Instalare (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env    # apoi completează BOT_TOKEN și ALLOWED_USER_IDS
.\start_bot.bat           # sau: .\.venv\Scripts\python bot.py
```

Ai nevoie de **ffmpeg** în PATH (sau setează `FFMPEG_PATH` în `.env`).

Pentru YouTube, yt-dlp recomandă și un runtime JavaScript (**deno**): `winget install DenoLand.Deno`.
Fără el, unele videoclipuri pot da erori.

Nu-ți știi ID-ul de Telegram? Pornește botul și scrie-i ceva — îți răspunde cu el. Pe ceilalți nu mai e
nevoie să-i treci în `.env`: îi aprobi din Telegram (vezi „Utilizatori noi”).

Dependențele sunt fixate în `requirements.txt` (în afară de `yt-dlp`, care trebuie ținut la zi).

### Pentru dezvoltare: teste

```powershell
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest
```

Testele nu ating `songs.db`, `cache/`, Telegram sau rețeaua (folosesc o bază temporară).

## Comenzi

- `/start` – instrucțiuni
- `/istoric` – ultimele 20 de melodii, ca butoane
- `/cauta <text>` – caută în melodiile salvate (fără diacritice, ordinea cuvintelor nu contează)
- `/random` – o melodie aleatorie
- `/invite` (sau `/invita`) – link de invitație pentru un prieten (vezi „Invitații”)

Doar pentru admini (`ADMIN_USER_IDS`; ceilalți nu le văd în meniu și nici nu le pot folosi):

- `/users` – cine are acces: din `.env`, aprobați din Telegram și cererile în așteptare
- `/allow <id>` – dă acces manual (și cuiva refuzat înainte)
- `/remove <id>` – scoate accesul imediat (nu și celor din `.env`)
- `/update` – actualizează yt-dlp, rulează testele și repornește botul (vezi „Întreținere”)

Poți trimite (sau da forward) și direct un **MP3 / fișier audio**: botul îl salvează în bibliotecă
fără să descarce nimic (după `file_id`). Fișierele trimise „ca document” sunt reîncărcate ca audio
(doar până la 20 MB — limită Telegram).

**Recunoaștere (ca Shazam):** trimite un mesaj vocal, o video-notă sau un clip cu muzică pe fundal
(10–15 secunde ajung). Botul recunoaște piesa cu [shazamio](https://github.com/shazamio/ShazamIO) și
oferă butoane „Descarcă” pentru primele 3 potriviri de pe YouTube (plus piesa din bibliotecă, dacă o ai).

**Radio** (în aplicație, meniul ⋯ al unei piese): pune în coadă ~20 de piese asemănătoare din mixul
YouTube Music — întâi cele pe care le ai deja, apoi cele noi, care se descarcă abia când le vine rândul.

**Rezumat lunar și anual:** pe 1 ale lunii, fiecare utilizator primește top 5 piese și top 3 artiști din
luna trecută (dacă botul a fost oprit pe 1, rezumatul pleacă la prima pornire până pe 7). Între 1 și 7
ianuarie vine și **rezumatul anului**: ascultări, minute, piese și artiști diferiți, luna cea mai activă,
top 5 piese și top 5 artiști. Fiecare rezumat pleacă o singură dată.

**Sincronizarea playlisturilor importate:** o dată pe zi, playlisturile importate din Spotify, Apple
Music, Yandex, Deezer sau YouTube sunt recitite din sursă; piesele noi se adaugă la final și primești
un mesaj. Se oprește per playlist din aplicație: playlist → ✎ Editează → „Sincronizare zilnică”.
Sursa e ținută separat de descriere: poți edita descrierea liber, sincronizarea se oprește doar din
comutatorul „Sincronizare zilnică”.

## Utilizatori noi

**Implicit, accesul e deschis** (`OPEN_ACCESS=1`): cine scrie botului în privat primește acces pe loc și
alege limba; fiecare admin primește **o singură dată** un anunț „🆕 Utilizator nou” cu numele, @username-ul,
ID-ul și comanda `/remove <id>` (fără butoane). Linkul public de pe GitHub e
`t.me/RezonanceAbot?start=github` — cine intră prin el apare la admin cu rândul **„🐙 A venit prin linkul
de pe GitHub”** (și în modul cu cerere). Cine a fost **refuzat** sau **scos** de un admin nu intră automat:
primește doar ID-ul, respectiv creează o cerere ✅/❌ ca mai jos.

Cu `OPEN_ACCESS=0` în `.env`, botul e privat: cine îi scrie și nu are acces primește „am trimis adminilor o cerere de acces”, iar
fiecare admin primește **o singură dată** un mesaj cu numele, @username-ul și ID-ul persoanei, plus
butoanele **✅ Aprobă** / **❌ Refuză**. Decizia se aplică imediat, fără repornire: în chat, în modul
inline, în aplicație (Mini App) și la rezumatul lunar / sincronizare.

- Cât timp cererea așteaptă, persoana primește doar „cererea așteaptă aprobarea” — adminii nu mai sunt
  anunțați din nou. În grupuri, mesajele necunoscuților sunt ignorate.
- Cine e **refuzat** nu mai poate crea cereri noi (primește doar ID-ul); îl poți aproba oricând cu `/allow <id>`.
- Cine e **scos** cu `/remove` își pierde accesul imediat și poate cere din nou.
- ID-urile din `ALLOWED_USER_IDS` și `ADMIN_USER_IDS` (`.env`) au acces **mereu** și nu pot fi scoase din Telegram — așa nu
  îți poți pierde niciodată accesul. Aprobații din Telegram sunt ținuți în bază (tabelul `users`).

## Invitații

Oricine are acces poate invita un prieten: `/invite` în chat sau, în aplicație, **Profil → 👥 Invită un
prieten** (se deschide fereastra de trimitere din Telegram). Linkul e `t.me/<bot>?start=inv_<cod>`.

- Cu accesul deschis (implicit), prietenul intră direct; cel care a invitat primește „🎉 X a primit acces”,
  iar adminii văd „Invitat de X” în anunț. Rândurile de mai jos descriu modul `OPEN_ACCESS=0`.
- **Invitația nu dă acces singură.** Prietenul care deschide linkul primește „X te-a invitat; adminul
  confirmă”, iar adminii primesc cererea obișnuită cu ✅/❌ și rândul „Invitat de X”. Cine a invitat află
  când linkul a fost folosit și când prietenul a fost aprobat.
- Un link merge **o singură dată** și e valabil **7 zile**; fiecare utilizator are cel mult **5 invitații
  active** (adminii fără limită). În aplicație vezi invitațiile (active, folosite — de cine și dacă a primit
  acces —, expirate) și le poți **anula**.
- Cine a fost **refuzat** de admin nu poate reveni printr-o invitație (codul nici nu se consumă). Dacă cel
  care a invitat își pierde accesul, linkurile lui nu mai merg. Un link expirat/folosit duce la cererea
  obișnuită către admin. Cine are deja acces și deschide un link pornește botul normal.

## Bug-uri, propuneri și anunțuri

- **🐞 Raportează un bug** / **💡 Propune ceva** (butoane în Ajutor și în anunț, sau `/bug`, `/idee`): de atunci,
  tot ce trimite utilizatorul — text, poze, capturi, video, voce, fișiere — ajunge imediat la fiecare admin, cu
  un antet (cine, ID, al câtelea mesaj), până apasă **✅ Gata** sau 15 minute fără mesaje. Comenzile și butoanele
  meniului închid raportul. Starea e în memorie (`services/feedback.py`).
- **`/anunt`** (doar admin): arată anunțul „botul e gata” (cum asculți, cum adaugi muzică, ecranul principal pe
  iPhone/Android, bug-uri și propuneri), apoi, după **📣 Trimite tuturor**, îl trimite fiecărui utilizator cu acces,
  în limba lui (~15 mesaje/s; la final primești câte au reușit) — `services/announce.py`.

## Mod inline

În orice chat scrii `@numele_botului text` și alegi melodia din bibliotecă; se trimite direct
în chatul ăla. Funcționează doar pentru `ALLOWED_USER_IDS`.

Modul inline trebuie activat o singură dată din **@BotFather**: `/setinline` → alegi botul →
scrii un text de ajutor (ex. `Caută o melodie…`).

## Aplicația din Telegram (Mini App)

La pornire, botul pornește un server local (port 8080) și un tunel Cloudflare gratuit
(`cloudflared`, instalat cu `winget install Cloudflare.cloudflared`). În chat apare butonul
**🎵 Muzică**, care deschide aplicația: toate melodiile, căutare, player, adăugare din link,
trimitere în chat, ștergere. Linkul tunelului se schimbă la fiecare pornire; botul actualizează
butonul singur. Au acces cei din `.env` și cei aprobați din Telegram (vezi „Utilizatori noi”).

În aplicație: ❤️ favorite (filtrul **Favorite**), secțiunea **Cele mai ascultate** (o ascultare
se numără după 30 de secunde sau la final, plus fiecare trimitere în chat) și **Versuri** în player,
de la [LRCLIB](https://lrclib.net) — sincronizate cu melodia când există. Versurile se țin în baza de date.

Aplicația se actualizează singură (Server-Sent Events, `/api/events`): piesele descărcate apar
în listă, playlisturile se schimbă la toți cei care le văd, iar un import în curs are un card cu
bară de progres în **Playlisturi**. Dacă legătura live nu merge, aplicația verifică la 30 de secunde.

Gesturi: glisare stânga/dreapta pe mini-player = piesa următoare/anterioară; tragere în jos pe
playerul mare = închidere; glisare pe o piesă din listă = „Adaugă în coadă”. Playerul ia culoarea
copertei (calculată pe server cu ffmpeg; pentru piesele vechi, în fundal la pornire).

**🎧 Ascultă în fundal** (în player sau în „Urmează”): Telegram oprește aplicația când e închisă sau când
treci în altă aplicație — e o limită a Mini App-urilor, nu a botului. Butonul trimite în chat **toată coada**,
de la piesa curentă, în ordinea de redare (cel mult 500 de piese, ~1 pe secundă, cât permite Telegram), apoi
închide aplicația. Apeși pe prima piesă și playerul nativ Telegram le cântă pe rând, **și cu ecranul blocat
sau în alte aplicații**. Mesajul de început are butonul **⏹ Oprește trimiterea**; o cerere nouă o înlocuiește pe
cea veche. Piesele din Radio încă nedescărcate se descarcă la rândul lor. Piesele trimise așa nu se numără
în statistici (o singură piesă trimisă cu „În chat” se numără, ca înainte).

**Confirmare la închidere:** cât timp cântă muzica în aplicație, Telegram întreabă înainte s-o închidă.

### Playerul în browser (cântă în fundal, ca Spotify)

În Telegram, un Mini App se oprește când ieși din el (iPhone) sau deschide o fereastră nouă la fiecare intrare
(Android). De aceea **aplicația deschisă din Telegram te trimite singură în browser** — Chrome pe Android, Safari
pe iPhone — cu un **link personal**. Acolo ai aceeași bibliotecă, playlisturi, coadă, favorite, statistici și
temă, iar muzica **cântă și cu ecranul blocat sau în alte aplicații**, trece singură la piesa următoare și are
⏮ ⏯ ⏭ pe ecranul de blocare.

- **Deschiderea automată:** la intrare apare „Se deschide playerul în browser…”; aplicația din Telegram se
  închide singură când browserul o acoperă. Dacă browserul nu s-a deschis: **▶ Deschide în browser** (încă o
  dată) sau **Copiază linkul**. **Rămâi în Telegram** ține minte alegerea; se poate reporni din Profil
  („Deschid automat în browser: DA/NU”). Un link de playlist trimis cuiva se deschide direct pe playlist și în
  browser (`?pl=<id>`). Linkul personal se refolosește (nu se face unul nou la fiecare deschidere).
- **Copiază linkul personal** (Profil): arată linkul cu butonul **📋 Copiază** și pașii (deschide Chrome /
  Safari, ține apăsat în bara de adresă → „Lipește și accesează”). Copierea se face la atingerea butonului,
  pentru că WebView-ul Telegram de pe Android nu lasă copierea automată.
- **📲 Pune pe ecranul principal** (Profil, în browser): pe **Android** pornește instalarea Chrome; pe
  **iPhone** arată pașii din Safari (Partajează → „Adaugă pe ecranul principal” → „Adaugă”) — Safari nu
  permite instalarea din pagină. Dacă pagina e deschisă în browserul din Telegram (nu în Safari), primul pas
  e „Deschide pagina în Safari”. Pe iPhone, în Safari, întrebarea apare și singură o dată („Nu acum” → peste
  14 zile, „Am adăugat” → niciodată). Manifest + iconițe: `/manifest.webmanifest`, `/icon-192.png`,
  `/icon-512.png`, `/apple-touch-icon.png`.
- **Mai multe ferestre** (aplicația deschisă de mai multe ori, sau Telegram + browser): cântă una singură.
  Fereastra care nu cântă arată piesa care cântă în cealaltă, cu timpul ei, iar pauză / următoarea /
  anterioara / derularea o comandă pe aceea; dacă pornești altă piesă, celelalte se opresc
  (`player_sync.py`, `/api/player`, `/api/player/cmd`). Ferestrele întreabă serverul la 3 s și la revenire;
  cu adresa fixă merg și evenimentele live (SSE).
- **Securitate:** tokenul are 32 de octeți aleatori și stă în fragmentul adresei (`#t=…`), care nu ajunge la
  server; în bază e salvat doar hash-ul lui (SHA-256). E valabil 30 de zile de la ultima folosire, cel mult
  5 dispozitive per utilizator (al 6-lea îl scoate pe cel mai vechi). Linkul e personal: cine îl are ascultă
  în numele tău — nu-l trimite nimănui.
- **Dispozitive conectate** (Profil): vezi unde e deschis playerul și **Deconectează** oricare; în browser
  ai și **Ieși de pe acest dispozitiv**. Când adminul scoate accesul cuiva (`/remove`), toate linkurile lui
  se anulează. Un link nou se poate cere doar din Telegram.
- **În browser** sunetul nu trece prin egalizator și nu există trecere lină între piese (iOS ar opri sunetul
  în fundal); restul merge la fel. Butonul „Ascultă în fundal” (prin chat) nu apare acolo.
- **Adresa:** pe laptopul-server botul are adresă fixă (`https://bot.silvrx.site`, Caddy, vezi mai jos), deci linkul și
  iconița de pe ecranul principal merg mereu, și după actualizări sau reporniri. *Doar fără `WEBAPP_URL`*
  (tunelul gratuit Cloudflare) adresa se schimbă la fiecare pornire și linkul trebuie redeschis din Telegram.

### Pe orice telefon

Aplicația ține cont de decupajul ecranului, Dynamic Island și bara de jos (în Telegram și în Safari), de
telefoanele mici (iPhone SE), de ecranul culcat (coperta în stânga, comenzile în dreapta) și de tablete
(o coloană centrată). Butoanele au minimum 44 px (pictogramele) / 40 px (cele cu text).
`python tools/ui_matrix.py --shots` deschide fiecare ecran la 11 mărimi (320×568 … 1920×1080, plus culcat) în
Chrome fără fereastră și raportează ce iese din ecran sau e prea mic; o parte rulează și în `pytest`
(sărită dacă nu e instalat Chrome, de exemplu în Docker).

### Pe PC (ecran de minimum 1024×600)

Playerul arată ca o aplicație desktop: meniu în stânga (Melodii / Playlisturi / Profil), conținut lat
(„Cele mai ascultate” și „Adăugate recent” una lângă alta, playlisturi într-o grilă deasă), bara playerului
jos, pe toată lățimea (piesa · ⏮ ⏯ ⏭ cu derulare · like, volum, playerul mare), playerul mare în două coloane
și meniurile (coada, sunet…) ca ferestre în centru. Sub 1024 px rămâne aspectul de telefon / tabletă.
Se aplică și în Telegram Desktop pe tot ecranul.

| Tastă | Ce face |
|---|---|
| Spațiu | pauză / play |
| ← / → | derulează ∓5 secunde |
| Shift + ← / → | piesa anterioară / următoare |
| / | caută în melodii |
| Esc | închide fereastra / playerul mare |

Scurtăturile nu reacționează cât timp scrii într-un câmp sau muți un glisor.

**Statistici** (Profil → 📊 Statistici): comutator **Lună / An** și săgeți ‹ › pentru perioadele
anterioare (până la prima ascultare). Arată ascultările, minutele (din durata pieselor; piesele fără
durată cunoscută se numără ca ascultare, fără minute), piesele și artiștii diferiți, un grafic pe zile
(lună) sau pe luni (an), top 5 piese (atinge una ca s-o pornești) și top 5 artiști. Se numără piesele
ascultate în aplicație **și** cele trimise în chat. Zilele și lunile sunt în ora locală a serverului
(`TZ`, în Docker `Europe/Chisinau`).

**Teme** (Profil → Temă): 11 aspecte — **Telegram** (implicit: culorile aplicației Telegram), Miez de
noapte, AMOLED, Luminos, Ocean, Pădure, Apus, Neon, Roz, Cafea, Nord. Tema se alege per utilizator, se
schimbă pe loc și se ține în bază (aceeași pe orice telefon). Și bara de sus a Telegram ia culoarea temei.
Culorile au contrast verificat de teste (text ≥ 4.5:1).

**Distribuire playlist** (butonul ⤴ din playlist): linkul e `t.me/<bot>?start=pl_<id>` — botul
răspunde cu un buton care deschide aplicația direct pe playlist. Cine primește linkul trebuie să fie
în `ALLOWED_USER_IDS`, iar playlistul trebuie să fie public (aplicația te întreabă dacă îl faci public).
Dacă ai un domeniu fix (`WEBAPP_URL`) și l-ai setat în @BotFather ca *Main Mini App*
(Bot Settings → Configure Mini App), linkul devine `t.me/<bot>?startapp=pl_<id>` și deschide
aplicația direct. Cu tunelul gratuit nu merge varianta asta, pentru că linkul aplicației se
schimbă la fiecare pornire.

### Adresă fixă prin Caddy (folosită pe laptopul-server)

Pe laptop, Caddy (cu domeniul din Cloudflare DNS) face HTTPS și trimite cererile la aplicație, care servește
HTTP simplu pe `127.0.0.1:8095`. Adresa publică: **`https://bot.silvrx.site`**.

1. `compose.yml` publică portul aplicației **doar** pe `127.0.0.1` al laptopului (`WEBAPP_HOST=0.0.0.0` în container).
2. Caddy (administrat separat, nu din proiectul ăsta):
   ```caddy
   bot.silvrx.site {
       reverse_proxy 127.0.0.1:8095
   }
   ```
3. În `.env`: `WEBAPP_URL=https://bot.silvrx.site/` și `docker compose up -d --force-recreate`.

Cu `WEBAPP_URL` setat, botul nu mai pornește tunelul Cloudflare; linkurile personale și iconițele rămân
aceleași după actualizări și reporniri. Cloudflare șterge `ETag`-ul paginii, așa că versiunea ei vine și în
antetul `X-Page-Version` (anunțul „versiune nouă”). Înainte se folosea Tailscale Funnel
(`server.<tailnet>.ts.net:8443`), acum oprit.

### Link fix cu domeniu propriu (tunel Cloudflare cu nume)

Costă doar domeniul (~1–10 $/an); Cloudflare (DNS + tunel) e gratuit.

1. Cumperi un domeniu (direct din Cloudflare → Domain Registration, sau de la alt registrar și îl
   adaugi în Cloudflare schimbând nameserverele).
2. Cloudflare Zero Trust → Networks → Tunnels → **Create a tunnel** (tip *Cloudflared*), nume ex. `musicbot`.
3. Rulezi o dată, în PowerShell ca Administrator, comanda dată de panou:
   `cloudflared.exe service install <token>` — tunelul devine serviciu Windows și pornește singur.
4. **Public Hostname**: ex. `muzica` + domeniul tău → Service `HTTP` → `localhost:8080` (sau `WEBAPP_PORT`).
5. În `.env`: `WEBAPP_URL=https://muzica.domeniul-tau.xyz` — botul nu mai pornește tunelul gratuit.
6. În @BotFather: Bot Settings → **Configure Mini App** → același link.
7. Repornești botul (`start_bot.bat`).

`start_bot.bat` oprește doar tunelul gratuit pornit de bot (`cloudflared … --url …`), nu și serviciul
tunelului cu nume.

Biblioteca e comună: fiecare poate șterge doar melodiile adăugate de el, iar adminii
(`ADMIN_USER_IDS` în `.env`, implicit primul ID din `ALLOWED_USER_IDS`) pot șterge orice.

MP3-urile descărcate se păstrează în `cache/` (implicit max 500 MB, setabil cu `CACHE_MAX_MB` în `.env`),
ca să poată fi redate în aplicație. Când cache-ul se umple, pleacă întâi piesele mici și vechi (botul le
poate lua oricând din nou de pe Telegram). Piesele de **peste 20 MB nu se șterg niciodată** din cache:
Telegram nu le mai dă înapoi botului, deci fără cache n-ar mai putea fi redate în aplicație. Dacă doar
ele depășesc limita, în jurnal apare un avertisment — mărește atunci `CACHE_MAX_MB`.
Melodiile mai vechi de peste 20 MB care nu sunt în cache nu pot fi redate în aplicație
(limită Telegram) — sunt trimise în chat.

**Linkuri către rețeaua locală** (`localhost`, `127.0.0.1`, `192.168.x.x`, `10.x.x.x` etc.) sunt refuzate,
atât în chat cât și în aplicație: botul nu deschide adrese din rețeaua ta.

## Import de playlisturi

Trimite botului (sau lipește în aplicație → 📚 Playlisturi → ⤓ Importă playlist) un link de
playlist / album / piesă de pe **Spotify, Apple Music, Yandex Music, Deezer**, sau un playlist
**YouTube / YouTube Music / SoundCloud**. Botul citește lista de piese, găsește fiecare piesă pe
YouTube (după artist, titlu și durată), o descarcă și creează un playlist nou în aplicație.
Maximum `IMPORT_MAX` piese (implicit 1000). Playlisturile trebuie să fie publice.
Un import lung se poate opri cu butonul **⏹ Oprește** de pe mesajul de progres; piesele
importate până atunci rămân în playlist.

### Spotify: playlisturi întregi

Fără chei API, de pe Spotify se citesc doar primele 100 de piese (din pagina publică). Pentru tot playlistul:

1. Intră pe [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) → **Create app**.
   La *Redirect URI* pune exact `http://127.0.0.1:8888/callback` și bifează **Web API**.
2. Copiază *Client ID* și *Client secret* în `.env` (`SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`).
3. Rulează o singură dată, cu botul oprit sau pornit:

   ```powershell
   .\.venv\Scripts\python spotify_login.py
   ```

   Se deschide browserul; loghează-te în Spotify și apasă **Agree**. Scriptul salvează
   `spotify_token.json`, pe care botul îl reînnoiește singur de acum încolo.

Limitare Spotify: prin API se pot citi complet doar playlisturile tale (create de contul cu care
te-ai logat) și albumele. Pentru playlisturile altora sau cele editoriale Spotify, botul folosește
pagina publică (primele 100 de piese). Dacă `spotify_token.json` lipsește sau e stricat, la fel.

## Pornire (și pornire automată cu Windows)

Dublu-click pe **`start_bot.bat`**. Scriptul oprește întâi o eventuală copie care rulează deja,
pornește botul și, dacă botul se oprește din cauza unei erori (fără internet, căderea
procesului etc.), îl repornește singur după 15 secunde. Jurnalul e în `logs\bot.log`; nivelul lui se
schimbă cu `LOG_LEVEL` în `.env` (`DEBUG`, `INFO` — implicit, `WARNING`, `ERROR`).

**O singură copie:** botul ține blocat fișierul `bot.lock` cât rulează. Dacă pornești o a doua copie
(ex. `python bot.py` într-o altă fereastră), ea scrie în jurnal „Botul rulează deja (PID …)” și se
oprește cu codul 3, iar `start_bot.bat` nu o mai repornește. Așa nu mai apare `TelegramConflictError`
(două copii care își fură mesajele).

**Codurile de ieșire:** `0` – oprire normală; `3` – rula deja o copie (nu se repornește); `4` – repornire
cerută de `/update` (`start_bot.bat` și serviciul systemd pornesc botul imediat din nou); orice alt cod –
eroare, repornire după 15 s (Windows) / 5 s (systemd).

### Task Scheduler (pornește singur la logarea în Windows)

Varianta rapidă — în PowerShell (înlocuiește calea dacă ai mutat folderul):

```powershell
schtasks /Create /TN "Bot muzica Telegram" /SC ONLOGON /DELAY 0000:30 /RL LIMITED /F `
  /TR "\"E:\tg miusic bot\start_bot.bat\""
```

Sau din interfață: **Win + R** → `taskschd.msc` → **Create Task…**

1. **General**: nume `Bot muzica Telegram`; *Run only when user is logged on*.
2. **Triggers** → New → *At log on* (opțional *Delay task for: 30 seconds*, ca să apuce să pornească internetul).
3. **Actions** → New → *Start a program*: `E:\tg miusic bot\start_bot.bat`, iar la *Start in*: `E:\tg miusic bot`.
4. **Conditions**: debifează *Start the task only if the computer is on AC power* (pentru laptop).
5. **Settings**: bifează *If the task fails, restart every 1 minute* (de 3 ori) și **debifează**
   *Stop the task if it runs longer than 3 days*.

De verificat: `schtasks /Run /TN "Bot muzica Telegram"` îl pornește imediat;
`schtasks /Delete /TN "Bot muzica Telegram" /F` îl scoate de la pornire.

## Întreținere

- **Backup zilnic**: botul face o copie a bazei (`songs.db`) în `backups\songs-AAAA-LL-ZZ.db`
  o dată pe zi (prima oară la ~15 s după pornire) și păstrează ultimele 7. Ca să restaurezi:
  oprește botul, șterge `songs.db-wal` și `songs.db-shm` (dacă există) și copiază backup-ul peste
  `songs.db`. Baza rulează în modul WAL, de aceea apar cele două fișiere în plus lângă ea.
- **Migrări**: schema bazei are o versiune (`PRAGMA user_version`). La pornire, botul aplică singur
  migrările lipsă; înainte, copiază baza existentă în `backups\songs-pre-vN.db` (N = versiunea nouă).
  Copia asta nu e ștearsă de rotația zilnică. Dacă o migrare eșuează, botul nu pornește, iar baza
  rămâne la versiunea de dinainte.
- **yt-dlp**: la pornire (și apoi la fiecare 6 ore) botul verifică în fundal dacă pe PyPI e o
  versiune nouă și le scrie adminilor (`ADMIN_USER_IDS`), cu butonul **⬆️ Actualizează acum**.
  Butonul (sau comanda `/update`) face totul din Telegram, într-un singur mesaj care arată pașii:
  1. actualizează doar yt-dlp (`pip install -U --upgrade-strategy only-if-needed "yt-dlp[default]"`);
  2. rulează testele (fără tokenul real în mediu); dacă pytest lipsește, le sare și te anunță;
  3. dacă pip sau testele eșuează, revine la versiunea de dinainte și **nu** repornește botul;
  4. dacă totul trece, așteaptă importurile de playlist în curs (cel mult 30 min) și repornește botul
     (codul 4); după pornire primești „yt-dlp X → Y”.

  Manual merge în continuare: `.\.venv\Scripts\pip install -U "yt-dlp[default]"`, apoi repornește botul.
  `/update` nu aduce **cod** nou — pentru asta folosește `deploy/update.sh` (vezi mai jos).

## Mutare pe server gratuit (Oracle Cloud + DuckDNS), cu Mini App

Ca botul să meargă non-stop fără PC-ul tău: un server Oracle Cloud „Always Free” (gratuit permanent),
un subdomeniu gratuit DuckDNS și Caddy, care face singur certificatul HTTPS. Adresa Mini App rămâne fixă.

1. **Server**: cont pe [cloud.oracle.com](https://cloud.oracle.com) (cere un card doar pentru verificare).
   *Compute → Instances → Create instance*: imagine **Ubuntu 24.04**, formă **VM.Standard.A1.Flex**
   (ARM, 1–4 OCPU, 6–24 GB RAM, gratuit). Dacă scrie „Out of capacity”, încearcă mai târziu sau altă
   *Availability domain*; varianta de rezervă e **VM.Standard.E2.1.Micro** (tot gratuită, mai slabă).
   Salvează cheia SSH și notează **IP-ul public**.
2. **Porturi**: la instanță → *Subnet → Security List → Add Ingress Rules*: sursă `0.0.0.0/0`, TCP,
   porturile `80` și `443`. (Firewall-ul din Ubuntu îl deschide scriptul.)
3. **Subdomeniu**: pe [duckdns.org](https://www.duckdns.org) te loghezi, alegi un nume (ex.
   `muzica-mea` → `muzica-mea.duckdns.org`), pui IP-ul serverului și copiezi **tokenul**.
4. **Pe PC** (în folderul botului), pregătește fișierele:
   ```powershell
   powershell -ExecutionPolicy Bypass -File deploy\pack_for_server.ps1
   scp -i cheia.key "$env:USERPROFILE\Desktop\musicbot.bundle" "$env:USERPROFILE\Desktop\musicbot-secrets.zip" ubuntu@IP:~
   ```
5. **Pe server** (`ssh -i cheia.key ubuntu@IP`):
   ```bash
   sudo apt-get install -y git unzip
   git clone ~/musicbot.bundle ~/tg-music-bot
   unzip ~/musicbot-secrets.zip -d ~/tg-music-bot && rm ~/musicbot-secrets.zip
   cd ~/tg-music-bot
   DOMAIN=muzica-mea.duckdns.org DUCKDNS_TOKEN=tokenul-tau bash deploy/install.sh
   ```
   Scriptul instalează ffmpeg, Python, deno și Caddy, pune `WEBAPP_URL=https://<domeniu>` în `.env`,
   rulează testele și pornește botul ca serviciu `musicbot` (pornește singur la boot și se repornește
   la erori). Fără `DOMAIN`, Mini App folosește tunelul Cloudflare gratuit, cu link nou la fiecare pornire.
6. **Oprește botul de pe PC** (închide fereastra `start_bot.bat` și scoate-l din Task Scheduler).
   Două copii pe calculatoare diferite își fură mesajele.

**YouTube pe server**: YouTube blochează uneori IP-urile de server („Sign in to confirm you're not a
bot”). Exportă `cookies.txt` din browser (de pe un cont YouTube secundar, cu o extensie de tip
„Get cookies.txt LOCALLY”), pune-l în folderul botului și setează `COOKIES_FILE=cookies.txt` în `.env`.

**Pe server, zilnic:**

| Ce | Comandă |
|---|---|
| Jurnal live | `journalctl -u musicbot -f` sau `tail -f logs/bot.log` |
| Repornire / oprire | `sudo systemctl restart musicbot` / `sudo systemctl stop musicbot` |
| Doar yt-dlp la zi | `bash deploy/update.sh --no-code` |
| Cod nou de pe PC | pe PC: `deploy\pack_for_server.ps1 -CodeOnly`, `scp` bundle-ul pe server, apoi `bash deploy/update.sh ~/musicbot.bundle` |

`update.sh` rulează testele înainte de repornire; dacă pică, botul rămâne pe versiunea veche. Tot el
recopiază serviciul systemd dacă `deploy/musicbot.service` s-a schimbat. Pentru yt-dlp e mai simplu
`/update` din Telegram.

## Docker (varianta folosită pe laptopul-server)

Botul rulează într-un singur container (`compose.yml`): Python 3.14, ffmpeg, deno și cloudflared sunt în
imagine, iar toate datele stau în **`./data`** (montat ca `/data`): `songs.db`, `cache/`, `backups/`, `logs/`,
`spotify_token.json`, plus `ytdlp/` (yt-dlp actualizat de `/update`) și `tmp/` (descărcări în curs).
Imaginea poate fi ștearsă și reconstruită oricând fără pierderi.

- **Securitate**: sistemul de fișiere al containerului e read-only, rulează ca utilizator obișnuit
  (`BOT_UID`/`BOT_GID` din `.env` = proprietarul lui `./data`), fără privilegii (`cap_drop: ALL`,
  `no-new-privileges`), cu limite de 2 CPU / 2 GB RAM, **fără niciun port publicat** (Mini App iese prin tunelul
  Cloudflare pornit de bot în container). Jurnalul Docker e rotit (5 × 20 MB).
- **Pornire / repornire**: `restart: unless-stopped` — pornește la boot (cu Docker) și după `/update`
  (codul 4); nu repornește după `docker compose stop`.
- **Ora** containerului e `Europe/Chisinau` (sau `TZ` din `.env`), pentru backup-ul zilnic și rezumatul lunar.

**/update în Docker** (yt-dlp nou fără imagine nouă):
1. instalează yt-dlp nou cu `pip --target` în `data/ytdlp.new` (pe volum, nu în imagine);
2. rulează testele cu el pus primul în `PYTHONPATH`; dacă pică, șterge `ytdlp.new` — botul nu se schimbă;
3. dacă trec, marchează `ytdlp.new` ca gata și repornește containerul;
4. la pornire, `docker/entrypoint.sh` (`python -m ytdlp_overlay`) mută `ytdlp.new` → `ytdlp` (vechiul rămâne în
   `ytdlp.old`). `data/ytdlp` e primul în `PYTHONPATH`, deci are prioritate față de yt-dlp din imagine și
   rămâne și după recrearea containerului. Când o imagine nouă aduce un yt-dlp mai nou, `data/ytdlp` e șters.

**Comenzi** (pe server, în folderul botului):

| Ce | Comandă |
|---|---|
| Stare | `docker compose ps` |
| Jurnal | `tail -f data/logs/bot.log` sau `docker compose logs -f bot` |
| Repornire / oprire | `docker compose restart bot` / `docker compose stop bot` |
| Cod nou de pe PC | pe PC `deploy\pack_for_server.ps1 -CodeOnly` + `scp` bundle-ul, apoi `bash deploy/docker-update.sh ~/musicbot.bundle` |
| Doar reconstruire | `bash deploy/docker-update.sh --no-code` |

`deploy/docker-update.sh` construiește imaginea nouă și rulează testele **în ea** cât timp containerul vechi
încă merge; doar dacă trec, înlocuiește containerul.

**Mutare de pe systemd pe Docker** (o singură dată): `sudo usermod -aG docker <user>`, adaugă în `.env`
`BOT_UID`/`BOT_GID` (`id -u` / `id -g`), `sudo systemctl disable --now musicbot`, mută `songs.db*`, `cache/`,
`backups/`, `logs/`, `spotify_token.json` în `data/`, apoi `docker compose up -d --build`.
`COOKIES_FILE`, dacă îl folosești, trebuie să fie `/data/cookies.txt`.

## Structura codului

| Fișier / folder | Ce face |
|---|---|
| `bot.py` | Punctul de intrare: jurnal, `bot.lock`, baza, aplicația, polling |
| `handlers/` | Handlerele Telegram pe teme (profil, bibliotecă, linkuri, fișiere audio / Shazam, inline). Ordinea routerelor contează — vezi `handlers/__init__.py` |
| `services/` | Logica: livrarea pieselor (`delivery`), importul (`importing`), fluxul unui link (`dispatch`), sincronizarea (`sync`) |
| `jobs.py` | Sarcinile din fundal: backup, verificarea yt-dlp, rezumatul lunar, culoarea copertelor |
| `runtime.py` | Starea comună: baza (deschisă abia după `bot.lock`), semafoare, linkul aplicației |
| `database.py`, `migrations.py` | Baza SQLite și migrările ei numerotate |
| `downloader.py`, `importer.py` | yt-dlp + ffmpeg; citirea playlisturilor din Spotify / Apple / Yandex / Deezer |
| `webapp.py`, `webapp/` | Serverul și pagina aplicației din Telegram (Mini App) |
| `access_control.py`, `handlers/admin.py` | Cine are acces (`.env` + aprobați din Telegram), comenzile de admin |
| `stats.py`, `themes.py`, `invites.py` | Statistici pe lună/an (ora locală ↔ UTC), lista temelor, invitațiile |
| `web_sessions.py` | Linkul personal pentru playerul din Safari (token → doar hash în bază) |
| `tools/ui_matrix.py` | Verificarea aplicației pe 8 mărimi de ecran (Chrome fără fereastră) |
| `services/updater.py` | `/update`: yt-dlp nou, teste, revenire la eșec, repornire cu codul 4 |
| `url_guard.py`, `instance_lock.py`, `audio_cache.py` | Refuzul linkurilor locale, o singură copie, cache-ul de MP3 |
| `tests/` | Testele (`python -m pytest`) |
| `deploy/` | Mutarea pe server Linux: `install.sh`, `update.sh`, serviciul systemd, `pack_for_server.ps1`, `docker-update.sh` |
| `Dockerfile`, `compose.yml`, `docker/`, `ytdlp_overlay.py` | Rularea în Docker; yt-dlp actualizat de `/update` pe volumul de date |
