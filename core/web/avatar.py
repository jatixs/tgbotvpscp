import html
import logging
from urllib.parse import urlsplit


def get_avatar_url(user: dict) -> str:
    raw = str(user.get("photo_url") or "🏳️")
    try:
        parsed = urlsplit(raw)
        if (
            parsed.scheme == "https"
            and parsed.hostname
            and parsed.username is None
            and parsed.password is None
        ):
            return raw
    except ValueError as exc:
        logging.debug("Ignoring malformed avatar URL: %s", exc)
    return ""


def get_avatar_html(user: dict) -> str:
    url = get_avatar_url(user)
    if url:
        safe_url = html.escape(url, quote=True)
        return f'<img src="{safe_url}" alt="ava" class="w-6 h-6 rounded-full flex-shrink-0">'
    raw = str(user.get("photo_url") or "🏳️")
    return f'<span class="text-lg leading-none select-none">{html.escape(raw)}</span>'
