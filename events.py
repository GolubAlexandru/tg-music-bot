"""Un mic „event bus” în memorie: trimite schimbările (piese, playlisturi, importuri) aplicațiilor
deschise, prin /api/events (Server-Sent Events).

Fiecare aplicație deschisă are o coadă proprie (per user_id). Evenimentele pot fi publicate și din
fire de execuție (Database rulează uneori prin asyncio.to_thread): ajung în bucla asyncio prin
call_soon_threadsafe.
"""

import asyncio
import logging
from collections import defaultdict

log = logging.getLogger("music_bot.events")

QUEUE_SIZE = 200   # dacă o aplicație nu citește (rețea lentă), evenimentele în plus se pierd


class EventBus:
    def __init__(self) -> None:
        self._subs: defaultdict[int, set[asyncio.Queue]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    # ---------------------------------------------------------- abonați (o conexiune SSE = o coadă)

    def subscribe(self, user_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._subs[user_id].add(q)
        return q

    def count(self, user_id: int) -> int:
        """Câte conexiuni live are utilizatorul (fiecare aplicație deschisă = una)."""
        return len(self._subs.get(user_id, ()))

    def unsubscribe(self, user_id: int, q: asyncio.Queue) -> None:
        self._subs[user_id].discard(q)
        if not self._subs[user_id]:
            del self._subs[user_id]

    def close_all(self) -> None:
        """La oprire: fiecare conexiune primește None și se închide."""
        for queues in self._subs.values():
            for q in queues:
                _put(q, None)

    # ---------------------------------------------------------- publicare

    def publish(self, user_id: int | None, event: str, data: dict) -> None:
        """Trimite evenimentul unui utilizator (sau tuturor, cu user_id=None). Thread-safe."""
        if self._loop is None or self._loop.is_closed():
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._deliver(user_id, event, data)
        else:
            self._loop.call_soon_threadsafe(self._deliver, user_id, event, data)

    def _deliver(self, user_id: int | None, event: str, data: dict) -> None:
        targets = list(self._subs) if user_id is None else [user_id]
        for uid in targets:
            for q in list(self._subs.get(uid, ())):
                _put(q, (event, data))

    def on_db_event(self, event: str, data: dict) -> None:
        """Ascultătorul pentru Database.subscribe: cine trebuie să afle de fiecare schimbare."""
        if event in ("song_added", "song_deleted"):          # biblioteca e comună
            self.publish(None, event, data)
        elif event == "playlist_changed":
            if data.get("is_public"):                         # îl văd toți în „Publice”
                self.publish(None, event, data)
            else:
                self.publish(data["owner_id"], event, data)


def _put(q: asyncio.Queue, item) -> None:
    try:
        q.put_nowait(item)
    except asyncio.QueueFull:
        pass


bus = EventBus()
