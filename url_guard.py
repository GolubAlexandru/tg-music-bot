"""Linkurile primite de la utilizatori nu au voie să ducă în rețeaua locală.

yt-dlp (extractorul „generic”) și importerul descarcă orice URL: fără verificarea asta, un link ca
http://192.168.1.1/ sau http://127.0.0.1:8080/ ar face botul să acceseze routerul sau propriul server.
Verificăm schema și toate adresele în care se rezolvă numele de domeniu.
"""

import asyncio
import ipaddress
import logging
import socket
from urllib.parse import urlparse

log = logging.getLogger("music_bot.url_guard")

_PASSTHROUGH_SCHEMES = ("spotify",)      # spotify:playlist:… — nu e o adresă de rețea


def _is_blocked_ip(text: str) -> bool:
    ip = ipaddress.ip_address(text.split("%", 1)[0])       # fără zona IPv6 („fe80::1%eth0”)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
            or ip.is_multicast or ip.is_unspecified)


async def _getaddrinfo(host: str, port: int):
    """Rezolvarea DNS (neblocantă); separată ca testele s-o poată înlocui."""
    return await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)


async def is_public_url(url: str) -> bool:
    """True dacă linkul poate fi deschis (http/https către o adresă publică, sau spotify:)."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    if scheme in _PASSTHROUGH_SCHEMES:
        return True
    if scheme not in ("http", "https"):
        return False
    try:
        host = parsed.hostname
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError:                    # port invalid („:abc”)
        return False
    if not host:
        return False
    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        return not _is_blocked_ip(host)    # IP scris direct în link
    except ValueError:
        pass                               # e un nume de domeniu
    try:
        infos = await _getaddrinfo(host, port)
    except (socket.gaierror, UnicodeError, OSError):
        return True                        # DNS nu răspunde: lăsăm yt-dlp să dea eroarea lui
    return not any(_is_blocked_ip(info[4][0]) for info in infos)


async def check_link(url: str, user_id: int) -> bool:
    """Ca is_public_url, plus un avertisment în jurnal când linkul e respins."""
    if await is_public_url(url):
        return True
    log.warning("Link respins (rețea privată / schemă nepermisă): host=%s user=%s",
                urlparse(url).hostname or url[:60], user_id)
    return False
