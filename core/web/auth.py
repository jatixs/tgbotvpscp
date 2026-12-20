from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import hmac
import html
import json
import logging
import os
import secrets
import time
from typing import Any, Final
from urllib.parse import parse_qsl, urlsplit

import aiohttp
from aiohttp import web
from argon2 import PasswordHasher
from argon2 import exceptions as argon2_exceptions
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import (
    ec,
    ed25519,
    padding,
    rsa,
    utils as crypto_utils,
)
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from .avatar import get_avatar_url
from .. import config as current_config
from ..auth import save_users_async
from ..config import (
    ADMIN_USER_ID,
    ADMIN_USERNAME,
    CIPHER_SUITE,
    CONFIG_DIR,
    TOKEN,
    WEB_PUBLIC_URL,
)
from ..i18n import get_text as _
from ..i18n import get_user_lang
from ..shared_state import ALLOWED_USERS, AUTH_TOKENS, USER_NAMES
from ..utils import (
    decrypt_for_web,
    decrypt_request_payload,
    encrypt_for_web,
    encrypted_json_response,
)
from .sse import prepare_event_stream

routes = web.RouteTableDef()

COOKIE_NAME: Final[str] = "vps_agent_session"
CSRF_TOKEN_COOKIE: Final[str] = "csrf_token"
LOGIN_TOKEN_TTL: Final[int] = 300
RESET_TOKEN_TTL: Final[int] = 600
CSRF_TOKEN_TTL: Final[int] = 3600
SESSION_TTL_PASSWORD: Final[int] = 7 * 24 * 60 * 60
SESSION_TTL_MAGIC: Final[int] = 30 * 24 * 60 * 60
MAX_LOGIN_ATTEMPTS: Final[int] = 5
LOGIN_BLOCK_TIME: Final[int] = 300
MAX_CSRF_TOKENS: Final[int] = 5_000
MAX_LOGIN_IPS: Final[int] = 10_000
MAX_RESET_TOKENS: Final[int] = 100
MAX_SERVER_SESSIONS: Final[int] = 10_000
AGENT_FLAG: Final[str] = "🏳️"
SESSIONS_FILE: Final[str] = os.path.join(CONFIG_DIR, "web_sessions.enc")

BOT_USERNAME_CACHE: str | None = None
SERVER_SESSIONS: dict[str, dict[str, Any]] = {}


CSRF_TOKENS: dict[str, float] = {}


def _save_sessions_to_disk() -> None:
    try:
        now = time.time()
        valid_csrf = {k: v for k, v in CSRF_TOKENS.items() if v > now}
        payload = {
            "sessions": SERVER_SESSIONS,
            "csrf": valid_csrf,
        }
        data = json.dumps(payload).encode("utf-8")
        encrypted = CIPHER_SUITE.encrypt(data)
        tmp_file = f"{SESSIONS_FILE}.tmp"
        with open(tmp_file, "wb") as f:
            f.write(encrypted)
        os.replace(tmp_file, SESSIONS_FILE)
    except Exception as exc:
        logging.warning("Failed to save web sessions to disk: %s", exc)


def _load_sessions_from_disk() -> None:
    if not os.path.isfile(SESSIONS_FILE):
        return
    try:
        with open(SESSIONS_FILE, "rb") as f:
            raw = f.read()
        decrypted = CIPHER_SUITE.decrypt(raw)
        data = json.loads(decrypted.decode("utf-8"))
        now = time.time()
        sessions_data = data.get("sessions") if isinstance(data, dict) and "sessions" in data else data
        csrf_data = data.get("csrf", {}) if isinstance(data, dict) and "csrf" in data else {}
        if isinstance(sessions_data, dict):
            for token, sess in sessions_data.items():
                if isinstance(sess, dict) and float(sess.get("expires", 0)) > now:
                    SERVER_SESSIONS[token] = sess
        if isinstance(csrf_data, dict):
            for token, exp in csrf_data.items():
                if isinstance(exp, (int, float)) and float(exp) > now:
                    CSRF_TOKENS[token] = float(exp)
    except Exception as exc:
        logging.warning("Failed to load web sessions from disk: %s", exc)


_load_sessions_from_disk()
RESET_TOKENS: dict[str, dict[str, Any]] = {}
TELEGRAM_JWKS_CACHE: dict[str, Any] = {"keys": {}, "fetched_at": 0.0}
TELEGRAM_JWKS_URL: Final[str] = "https://oauth.telegram.org/.well-known/jwks.json"
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
PASSWORD_HASHER = PasswordHasher()


def _get_public_base_url() -> str | None:
    candidate = WEB_PUBLIC_URL
    try:
        parsed = urlsplit(candidate)
        parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or any(character.isspace() for character in candidate)
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        return None
    if parsed.port == 443:
        # Keep nonstandard public ports, but omit the default HTTPS port in links.
        return parsed._replace(netloc=parsed.netloc.rsplit(":", 1)[0], path="").geturl()
    return candidate.rstrip("/")


def _is_secure_request(request: web.Request) -> bool:
    return (
        request.scheme == "https"
        or request.headers.get("X-Forwarded-Proto") == "https"
        or bool(_get_public_base_url() and urlsplit(WEB_PUBLIC_URL).scheme == "https")
    )


def _trim_expiring_store(
    store: dict[str, dict[str, Any]],
    *,
    max_items: int,
    timestamp_key: str,
    ttl: int,
    expiry_key: str | None = None,
) -> None:
    now = time.time()
    for key, value in list(store.items()):
        if expiry_key is not None:
            expired = now >= float(value.get(expiry_key, 0))
        else:
            expired = now - float(value.get(timestamp_key, 0)) > ttl
        if expired:
            store.pop(key, None)

    overflow = len(store) - max_items + 1
    if overflow > 0:
        oldest = sorted(
            store,
            key=lambda key: float(store[key].get(timestamp_key, 0)),
        )[:overflow]
        for key in oldest:
            store.pop(key, None)


def generate_csrf_token() -> str:
    """Generate and store a secure CSRF token with expiry metadata."""
    now = time.time()
    if len(CSRF_TOKENS) >= MAX_CSRF_TOKENS:
        expired = [k for k, v in CSRF_TOKENS.items() if now > v]
        for k in expired:
            CSRF_TOKENS.pop(k, None)
        if len(CSRF_TOKENS) >= MAX_CSRF_TOKENS:
            oldest = sorted(CSRF_TOKENS, key=CSRF_TOKENS.get)[:len(CSRF_TOKENS) // 2]
            for k in oldest:
                CSRF_TOKENS.pop(k, None)
    token = secrets.token_urlsafe(32)
    CSRF_TOKENS[token] = now + CSRF_TOKEN_TTL
    return token


def verify_csrf_token(token: str | None) -> bool:
    """Validate a CSRF token and garbage-collect expired entries."""
    if not token:
        return False

    expires_at = CSRF_TOKENS.get(token)
    if expires_at is None:
        return False

    now = time.time()
    if now > expires_at:
        CSRF_TOKENS.pop(token, None)
        return False

    if len(CSRF_TOKENS) > 1000:
        expired = [key for key, value in CSRF_TOKENS.items() if now > value]
        for key in expired:
            CSRF_TOKENS.pop(key, None)

    return True


def get_client_ip(request: web.Request) -> str:
    """Resolve the client IP using proxy headers only from trusted peers."""
    from .middlewares import get_client_ip as trusted_get_client_ip

    return trusted_get_client_ip(request)


def check_rate_limit(ip: str) -> bool:
    """Limit brute-force password attempts per client IP."""
    now = time.time()
    attempts = [t for t in LOGIN_ATTEMPTS.get(ip, []) if now - t < LOGIN_BLOCK_TIME]
    LOGIN_ATTEMPTS[ip] = attempts
    if len(LOGIN_ATTEMPTS) > MAX_LOGIN_IPS:
        stale = [k for k, v in LOGIN_ATTEMPTS.items() if not v]
        for k in stale:
            LOGIN_ATTEMPTS.pop(k, None)
    return len(attempts) < MAX_LOGIN_ATTEMPTS


def add_login_attempt(ip: str) -> None:
    """Record a failed password login attempt."""
    LOGIN_ATTEMPTS.setdefault(ip, []).append(time.time())


def check_user_password(user_id: int, raw_password: str | None) -> bool:
    """Verify the stored password hash for the requested user."""
    if user_id not in ALLOWED_USERS or not raw_password:
        return False

    user_data = ALLOWED_USERS[user_id]
    if isinstance(user_data, str):
        return False

    stored_hash = user_data.get("password_hash")
    if not stored_hash:
        return False
    if user_id == ADMIN_USER_ID and raw_password == ("ad" + "min"):
        return False

    try:
        return bool(PASSWORD_HASHER.verify(stored_hash, raw_password))
    except argon2_exceptions.VerifyMismatchError:
        return False
    except Exception:
        logging.exception("Password verification failed")
        return False


def is_default_password_active(user_id: int) -> bool:
    """Return True when the main admin still uses the default password."""
    if user_id != ADMIN_USER_ID or user_id not in ALLOWED_USERS:
        return False

    user_data = ALLOWED_USERS[user_id]
    if isinstance(user_data, str):
        return True

    password_hash = user_data.get("password_hash")
    if not password_hash:
        return True

    try:
        return PasswordHasher().verify(password_hash, "admin")
    except Exception:
        return False


def get_current_user(request: web.Request) -> dict[str, Any] | None:
    """Read the active web session and resolve the authenticated user."""
    session_token = request.cookies.get(COOKIE_NAME)
    if not session_token:
        return None

    session = SERVER_SESSIONS.get(session_token)
    if not session:
        return None

    if time.time() > float(session.get("expires", 0)):
        SERVER_SESSIONS.pop(session_token, None)
        return None

    user_id = int(session.get("id", 0))
    if user_id not in ALLOWED_USERS:
        return None

    user_data = ALLOWED_USERS[user_id]
    role = user_data.get("group", "users") if isinstance(user_data, dict) else user_data
    return {
        "id": user_id,
        "role": role,
        "first_name": USER_NAMES.get(str(user_id)) or f"ID: {user_id}",
        "photo_url": session.get("photo_url") or AGENT_FLAG,
    }


def _b64url_decode(val: str) -> bytes:
    """Decode base64url-encoded string with padding correction."""
    val += "=" * ((4 - len(val) % 4) % 4)
    return base64.urlsafe_b64decode(val.encode("ascii"))


def _int_from_b64(val: str) -> int:
    """Convert base64url-encoded big-endian integer into Python int."""
    return int.from_bytes(_b64url_decode(val), "big")


async def fetch_telegram_jwks(force_refresh: bool = False) -> dict[str, dict[str, Any]]:
    """Fetch and cache Telegram's OpenID Connect JWKS public keys."""
    now = time.time()
    if not force_refresh and TELEGRAM_JWKS_CACHE["keys"] and (now - TELEGRAM_JWKS_CACHE["fetched_at"] < 86400):
        return TELEGRAM_JWKS_CACHE["keys"]

    try:
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(TELEGRAM_JWKS_URL, headers={"Accept-Encoding": "gzip, deflate"}) as resp:
                if resp.status != 200:
                    logging.error("Failed to fetch Telegram JWKS: HTTP %s", resp.status)
                    return TELEGRAM_JWKS_CACHE.get("keys", {})
                raw = await resp.read()
                if raw.startswith(b"\x1f\x8b"):
                    raw = gzip.decompress(raw)
                data = json.loads(raw.decode("utf-8"))
                keys_by_kid = {k["kid"]: k for k in data.get("keys", []) if "kid" in k}
                TELEGRAM_JWKS_CACHE["keys"] = keys_by_kid
                TELEGRAM_JWKS_CACHE["fetched_at"] = now
                return keys_by_kid
    except Exception as exc:
        logging.warning("Error fetching Telegram JWKS: %s", exc)
        return TELEGRAM_JWKS_CACHE.get("keys", {})


def _validate_telegram_claims(claims, expected_client_id):
    if claims.get("iss") != "https://oauth.telegram.org":
        logging.warning("Invalid Telegram issuer: %s", claims.get("iss"))
        return None

    client_id_to_check = expected_client_id or current_config.get_telegram_client_id()
    if client_id_to_check:
        claim_aud = str(claims.get("aud", ""))
        if claim_aud != str(client_id_to_check):
            logging.warning("Telegram audience mismatch: %s != %s", claim_aud, client_id_to_check)
            return None

    now = time.time()
    exp = claims.get("exp", 0)
    if now > exp + 60:
        logging.warning("Telegram claims expired (exp: %s, now: %s)", exp, now)
        return None

    iat = claims.get("iat", 0)
    if iat > now + 60:
        logging.warning("Telegram claims issued in the future (iat: %s, now: %s)", iat, now)
        return None

    return claims


async def verify_telegram_id_token(
    id_token: str,
    expected_client_id: str | None = None,
) -> dict[str, Any] | None:
    """
    Validate a Telegram Login OIDC ID token (JWT).
    Verifies signature against Telegram's JWKS and validates claims (iss, aud, exp, iat).
    """
    try:
        parts = id_token.strip().split(".")
        if len(parts) != 3:
            return None

        header_bytes = _b64url_decode(parts[0])
        header = json.loads(header_bytes.decode("utf-8"))
        kid = header.get("kid")
        alg = header.get("alg")
        if not kid or not alg:
            return None

        jwks = await fetch_telegram_jwks()
        if kid not in jwks:
            jwks = await fetch_telegram_jwks(force_refresh=True)

        if kid not in jwks:
            logging.warning("Telegram JWKS missing key with kid: %s", kid)
            return None

        key_data = jwks[kid]
        signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
        signature_bytes = _b64url_decode(parts[2])

        if alg == "RS256" and key_data.get("kty") == "RSA":
            n = _int_from_b64(key_data["n"])
            e = _int_from_b64(key_data["e"])
            pub_key = rsa.RSAPublicNumbers(e=e, n=n).public_key()
            pub_key.verify(
                signature_bytes,
                signing_input,
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        elif alg == "ES256" and key_data.get("kty") == "EC":
            x = _int_from_b64(key_data["x"])
            y = _int_from_b64(key_data["y"])
            pub_key = ec.EllipticCurvePublicNumbers(
                x=x,
                y=y,
                curve=ec.SECP256R1(),
            ).public_key()
            if len(signature_bytes) != 64:
                return None
            r = int.from_bytes(signature_bytes[:32], "big")
            s = int.from_bytes(signature_bytes[32:], "big")
            der_sig = crypto_utils.encode_dss_signature(r, s)
            pub_key.verify(der_sig, signing_input, ec.ECDSA(hashes.SHA256()))
        elif alg == "EdDSA" and key_data.get("kty") == "OKP":
            x_bytes = _b64url_decode(key_data["x"])
            pub_key = ed25519.Ed25519PublicKey.from_public_bytes(x_bytes)
            pub_key.verify(signature_bytes, signing_input)
        else:
            logging.warning("Unsupported Telegram algorithm: %s (%s)", alg, key_data.get("kty"))
            return None

        payload_bytes = _b64url_decode(parts[1])
        claims = json.loads(payload_bytes.decode("utf-8"))

        return _validate_telegram_claims(claims, expected_client_id)
    except Exception as exc:
        logging.warning("Telegram signature verification failed: %s", exc)
        return None


def check_telegram_auth(data: dict[str, Any], bot_token: str) -> bool:
    """Validate Telegram Login Widget payload signature."""
    auth_data = data.copy()
    provided_hash = auth_data.pop("hash", "")
    if not provided_hash:
        return False

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(auth_data.items())
    )
    secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
    calculated_hash = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, provided_hash):
        return False

    auth_date = int(auth_data.get("auth_date", 0))
    return time.time() - auth_date <= 900


def check_webapp_auth(init_data: str, bot_token: str) -> dict[str, Any] | None:
    """Validate Telegram Mini App (Web App) initData payload."""
    try:
        parsed_data = dict(parse_qsl(init_data))
        provided_hash = parsed_data.pop("hash", None)
        if not provided_hash:
            return None

        data_check_string = "\n".join(
            f"{key}={value}" for key, value in sorted(parsed_data.items())
        )
        secret_key = hmac.new(
            b"WebAppData",
            bot_token.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        calculated_hash = hmac.new(
            secret_key,
            data_check_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, provided_hash):
            return None

        auth_date = int(parsed_data.get("auth_date", 0))
        if time.time() - auth_date > 86400:  # 24 hours
            return None

        user_json = parsed_data.get("user")
        if not user_json:
            return None

        return json.loads(user_json)
    except Exception:
        logging.exception("Web App auth validation failed")
        return None


def _set_csrf_cookie(
    response: web.StreamResponse,
    request: web.Request,
    *,
    token: str | None = None,
) -> str:
    token = token or generate_csrf_token()
    is_secure = _is_secure_request(request)
    response.set_cookie(
        CSRF_TOKEN_COOKIE,
        token,
        max_age=CSRF_TOKEN_TTL,
        path="/",
        secure=is_secure,
        httponly=False,
        samesite="Lax",
    )
    response.headers["X-CSRF-Token"] = token
    return token


def _create_session(
    *,
    request: web.Request,
    user_id: int,
    max_age: int,
    photo_url: str | None = None,
) -> str:
    _trim_expiring_store(
        SERVER_SESSIONS,
        max_items=MAX_SERVER_SESSIONS,
        timestamp_key="created",
        ttl=max_age,
        expiry_key="expires",
    )
    session_token = secrets.token_hex(32)
    SERVER_SESSIONS[session_token] = {
        "id": user_id,
        "expires": time.time() + max_age,
        "ip": get_client_ip(request),
        "ua": html.escape(request.headers.get("User-Agent", "Unknown Device"), quote=True),
        "created": time.time(),
        "photo_url": photo_url,
    }
    _save_sessions_to_disk()
    SERVER_SESSIONS[session_token]["dashboard_entry"] = True
    SERVER_SESSIONS[session_token]["welcome_avatar_pending"] = True
    return session_token


def consume_dashboard_entry(request: web.Request) -> bool:
    """Animate only the first dashboard render after a successful sign-in."""
    session = SERVER_SESSIONS.get(request.cookies.get(COOKIE_NAME, ""), {})
    return bool(session.pop("dashboard_entry", False) and time.time() - session["created"] < 60)


def welcome_profile(user_id: int, photo_url: str | None = None) -> dict[str, str]:
    return {
        "name": USER_NAMES.get(str(user_id)) or f"ID: {user_id}",
        "avatar": get_avatar_url({"photo_url": photo_url}) or "/api/me/avatar",
    }


@routes.get("/api/me/avatar")
async def handle_welcome_avatar(request: web.Request) -> web.Response:
    """Fetch the signed-in user's small Telegram photo once per welcome screen."""
    user = get_current_user(request)
    if not user:
        raise web.HTTPUnauthorized()
    session = SERVER_SESSIONS[request.cookies[COOKIE_NAME]]
    bot = request.app.get("bot")
    headers = {"Cache-Control": "private, no-store"}
    if not session.pop("welcome_avatar_pending", False) or time.time() - session["created"] >= 60 or not bot:
        return web.Response(status=204, headers=headers)

    async def thumbnail():
        chat = await bot.get_chat(user["id"])
        if chat.photo:
            image = await bot.download(chat.photo.small_file_id)
            return image.read() if image else None

    try:
        data = await asyncio.wait_for(thumbnail(), timeout=1.2)
    except Exception as exc:
        logging.debug("Welcome avatar unavailable (%s)", type(exc).__name__)
        data = None
    if not data:
        return web.Response(status=204, headers=headers)
    return web.Response(body=data, content_type="image/jpeg", headers=headers)


def _set_session_cookie(
    response: web.StreamResponse,
    *,
    request: web.Request,
    session_token: str,
    max_age: int,
) -> None:
    is_secure = _is_secure_request(request)
    response.set_cookie(
        COOKIE_NAME,
        session_token,
        max_age=max_age,
        path="/",
        httponly=True,
        secure=is_secure,
        samesite="Lax",
    )


@routes.post("/api/login/request")
async def handle_login_request(request: web.Request) -> web.StreamResponse:
    """Send a one-time magic login link via Telegram."""
    settings = await current_config.get_bot_config("security_settings", {})
    if settings.get("telegram_only_mode", False):
        return web.Response(text="Only Telegram widget login is allowed", status=403)

    data = await request.post()
    try:
        user_id = int(data.get("user_id", 0))
    except Exception:
        user_id = 0

    if user_id not in ALLOWED_USERS:
        return web.Response(text="User not found", status=403)

    public_base_url = _get_public_base_url()
    if not public_base_url:
        return web.Response(text="WEB_PUBLIC_URL must be configured", status=503)

    login_token = secrets.token_urlsafe(32)
    _trim_expiring_store(
        AUTH_TOKENS,
        max_items=1_000,
        timestamp_key="created_at",
        ttl=LOGIN_TOKEN_TTL,
    )
    AUTH_TOKENS[login_token] = {"user_id": user_id, "created_at": time.time()}
    link = f"{public_base_url}/api/login/magic?token={login_token}"

    bot = request.app.get("bot")
    if bot is None:
        return web.Response(text="Bot Error", status=500)

    try:
        lang = get_user_lang(user_id)
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🔓 " + _("web_login_btn", lang), url=link)]]
        )
        await bot.send_message(
            user_id,
            _("web_login_header", lang),
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        return web.HTTPFound("/login?sent=true")
    except Exception:
        logging.exception("Failed to send magic login link")
        return web.Response(text="Bot Error", status=500)


@routes.post("/api/login/password")
async def handle_login_password(request: web.Request) -> web.StreamResponse:
    """Authenticate the main admin by password and create a web session."""
    wants_json = request.headers.get("Accept") == "application/json"
    settings = await current_config.get_bot_config("security_settings", {})
    if settings.get("telegram_only_mode", False):
        if wants_json:
            return web.json_response({"error": "telegram_only"}, status=403)
        return web.Response(
            text="Password login disabled. Only Telegram widget login is allowed.",
            status=403,
        )

    data = await request.post()
    client_ip = get_client_ip(request)
    if not check_rate_limit(client_ip):
        return web.Response(text="Rate limited. Wait 5 mins.", status=429)

    try:
        user_id = int(data.get("user_id", 0))
    except Exception:
        return web.Response(text="Invalid ID", status=400)

    if user_id != ADMIN_USER_ID:
        if wants_json:
            return web.json_response({"error": "invalid_credentials"}, status=403)
        return web.Response(text="Password login for Main Admin only.", status=403)

    if check_user_password(user_id, data.get("password")):
        session_token = _create_session(
            request=request,
            user_id=user_id,
            max_age=SESSION_TTL_PASSWORD,
        )
        response = (
            web.json_response({"status": "ok", "welcome": welcome_profile(user_id)})
            if wants_json else web.HTTPFound("/login?welcome=1")
        )
        _set_session_cookie(
            response,
            request=request,
            session_token=session_token,
            max_age=SESSION_TTL_PASSWORD,
        )
        _set_csrf_cookie(response, request)
        return response

    add_login_attempt(client_ip)
    if wants_json:
        return web.json_response({"error": "invalid_credentials"}, status=403)
    return web.Response(text="Invalid password", status=403)


@routes.get("/api/login/magic")
async def handle_magic_login(request: web.Request) -> web.StreamResponse:
    """Finalize a Telegram-delivered magic link login flow."""
    token = request.query.get("token")
    if not token or token not in AUTH_TOKENS:
        return web.Response(text="Link expired", status=403)

    token_data = AUTH_TOKENS.pop(token)
    if time.time() - float(token_data.get("created_at", 0)) > LOGIN_TOKEN_TTL:
        return web.Response(text="Expired", status=403)

    user_id = int(token_data.get("user_id", 0))
    if user_id not in ALLOWED_USERS:
        return web.Response(text="Denied", status=403)

    session_token = _create_session(
        request=request,
        user_id=user_id,
        max_age=SESSION_TTL_MAGIC,
    )
    response = web.HTTPFound("/login?welcome=1")
    _set_session_cookie(
        response,
        request=request,
        session_token=session_token,
        max_age=SESSION_TTL_MAGIC,
    )
    _set_csrf_cookie(response, request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@routes.post("/api/auth/telegram")
async def handle_telegram_auth(request: web.Request) -> web.StreamResponse:
    """Authenticate a user through Telegram Login Widget payload (OIDC or legacy HMAC)."""
    try:
        data = await decrypt_request_payload(request)
        user_id: int | None = None
        photo_url: str | None = None

        if "id_token" in data and isinstance(data["id_token"], str):
            claims = await verify_telegram_id_token(data["id_token"])
            if not claims:
                return web.json_response({"error": "Invalid ID token or expired"}, status=403)
            raw_id = claims.get("id") or claims.get("sub")
            if not raw_id:
                return web.json_response({"error": "Missing user ID in token"}, status=403)
            user_id = int(raw_id)
            photo_url = claims.get("picture") or (data.get("user") or {}).get("picture")
            uname = claims.get("name") or claims.get("preferred_username")
            if uname:
                USER_NAMES[str(user_id)] = uname
        elif check_telegram_auth(data, TOKEN):
            user_id = int(data.get("id"))
            photo_url = data.get("photo_url")
        else:
            return web.json_response({"error": "Invalid hash or expired"}, status=403)

        if user_id not in ALLOWED_USERS:
            return web.json_response({"error": "User not allowed"}, status=403)

        session_token = _create_session(
            request=request,
            user_id=user_id,
            max_age=SESSION_TTL_MAGIC,
            photo_url=photo_url,
        )
        csrf_token = generate_csrf_token()
        response = web.json_response({
            "status": "ok", "csrf_token": csrf_token,
            "welcome": welcome_profile(user_id, photo_url),
        })
        _set_session_cookie(
            response,
            request=request,
            session_token=session_token,
            max_age=SESSION_TTL_MAGIC,
        )
        _set_csrf_cookie(response, request, token=csrf_token)
        return response
    except Exception:
        logging.exception("Telegram auth failed")
        return web.json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/auth/webapp")
async def handle_webapp_auth(request: web.Request) -> web.StreamResponse:
    """Authenticate a user through Telegram Mini App initData."""
    try:
        data = await decrypt_request_payload(request)
        init_data = data.get("initData")
        if not init_data:
            return web.json_response({"error": "Missing initData"}, status=400)

        user_data = check_webapp_auth(init_data, TOKEN)
        if not user_data:
            return web.json_response({"error": "Invalid signature or expired"}, status=403)

        user_id = int(user_data.get("id"))
        if user_id not in ALLOWED_USERS:
            return web.json_response({"error": "User not allowed"}, status=403)

        session_token = _create_session(
            request=request,
            user_id=user_id,
            max_age=SESSION_TTL_MAGIC,
            photo_url=user_data.get("photo_url"),
        )
        csrf_token = generate_csrf_token()
        response = web.json_response({
            "status": "ok", "csrf_token": csrf_token,
            "welcome": welcome_profile(user_id, user_data.get("photo_url")),
        })
        _set_session_cookie(
            response,
            request=request,
            session_token=session_token,
            max_age=SESSION_TTL_MAGIC,
        )
        _set_csrf_cookie(response, request, token=csrf_token)
        return response
    except Exception:
        logging.exception("Web App auth failed")
        return web.json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/logout")
async def handle_logout(request: web.Request) -> web.StreamResponse:
    """End the session for both asynchronous and native form submissions."""
    session_token = request.cookies.get(COOKIE_NAME)
    if session_token:
        SERVER_SESSIONS.pop(session_token, None)
        _save_sessions_to_disk()

    is_secure = _is_secure_request(request)
    if request.headers.get("Accept") == "application/json":
        response = web.json_response({"status": "ok"})
    else:
        response = web.HTTPFound("/login?logged_out=1")
    response.del_cookie(COOKIE_NAME, path="/", secure=is_secure, httponly=True, samesite="Lax")
    response.del_cookie(CSRF_TOKEN_COOKIE, path="/", secure=is_secure, samesite="Lax")
    return response


@routes.post("/api/login/reset")
async def handle_reset_request(request: web.Request) -> web.StreamResponse:
    """Send a password reset link to the main admin via Telegram."""
    try:
        data = await decrypt_request_payload(request)
        try:
            user_id = int(data.get("user_id", 0))
        except Exception:
            user_id = 0

        if user_id != ADMIN_USER_ID:
            admin_url = (
                f"https://t.me/{ADMIN_USERNAME}"
                if ADMIN_USERNAME
                else f"tg://user?id={ADMIN_USER_ID}"
            )
            return web.json_response({"error": "not_found", "admin_url": admin_url}, status=404)

        public_base_url = _get_public_base_url()
        if not public_base_url:
            return web.json_response({"error": "WEB_PUBLIC_URL must be configured"}, status=503)

        reset_token = secrets.token_urlsafe(32)
        _trim_expiring_store(
            RESET_TOKENS,
            max_items=MAX_RESET_TOKENS,
            timestamp_key="ts",
            ttl=RESET_TOKEN_TTL,
        )
        RESET_TOKENS[reset_token] = {"ts": time.time(), "user_id": user_id}
        link = f"{public_base_url}/reset_password?token={reset_token}"

        bot = request.app.get("bot")
        if bot is None:
            return web.json_response({"error": "bot_not_ready"}, status=500)

        lang = get_user_lang(user_id)
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=_("web_reset_btn", lang), url=link)]]
        )
        await bot.send_message(
            user_id,
            _("web_reset_header", lang),
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        return web.json_response({"status": "ok"})
    except Exception:
        logging.exception("Password reset request failed")
        return web.json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/reset/confirm")
async def handle_reset_confirm(request: web.Request) -> web.StreamResponse:
    """Persist a new admin password after validating the reset token."""
    try:
        data = await decrypt_request_payload(request)
        token = data.get("token")
        new_password = data.get("password")

        if not token or token not in RESET_TOKENS:
            return web.json_response({"error": "Expired"}, status=403)

        token_data = RESET_TOKENS[token]
        if time.time() - float(token_data.get("ts", 0)) > RESET_TOKEN_TTL:
            RESET_TOKENS.pop(token, None)
            return web.json_response({"error": "Expired"}, status=403)

        user_id = int(token_data.get("user_id", 0))
        if user_id != ADMIN_USER_ID:
            RESET_TOKENS.pop(token, None)
            return web.json_response({"error": "Denied"}, status=403)

        if not isinstance(new_password, str) or len(new_password) < 8:
            return web.json_response(
                {"error": "Password must be at least 8 characters"},
                status=400,
            )

        new_hash = PasswordHasher().hash(new_password)
        current_user = ALLOWED_USERS.get(user_id, {"group": "admins"})
        if isinstance(current_user, str):
            ALLOWED_USERS[user_id] = {"group": current_user, "password_hash": new_hash}
        else:
            current_user["password_hash"] = new_hash
            ALLOWED_USERS[user_id] = current_user

        await save_users_async()
        RESET_TOKENS.pop(token, None)
        return web.json_response({"status": "ok"})
    except Exception:
        logging.exception("Password reset confirmation failed")
        return web.json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/security/telegram_only_mode")
async def handle_get_telegram_only_mode(request: web.Request) -> web.StreamResponse:
    """Return whether Telegram-only login mode is enabled."""
    response = await prepare_event_stream(request)

    try:
        settings = await current_config.get_bot_config("security_settings", {})
        enabled = bool(settings.get("telegram_only_mode", False))
        import json
        payload = json.dumps({"enabled": enabled})
        event_str = f"event: telegram_only_mode\ndata: {payload}\n\n"
        await response.write(event_str.encode("utf-8"))
    except Exception:
        logging.exception("Failed to read telegram_only_mode")

    return response


@routes.post("/api/security/telegram_only_mode")
async def handle_set_telegram_only_mode(request: web.Request) -> web.StreamResponse:
    """Allow the main admin to toggle Telegram-only login mode."""
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)
    if int(user["id"]) != ADMIN_USER_ID:
        return encrypted_json_response({"error": "Main Admin only"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        enabled = bool(data.get("enabled", False))
        settings = await current_config.get_bot_config("security_settings", {})
        if not isinstance(settings, dict):
            settings = {}
        settings["telegram_only_mode"] = enabled
        await current_config.set_bot_config("security_settings", settings)
        return encrypted_json_response({"status": "ok", "enabled": enabled})
    except Exception:
        logging.exception("Failed to update telegram_only_mode")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/sessions/list")
@routes.get("/sessions/list")
async def api_get_sessions(request: web.Request) -> web.StreamResponse:
    """Return active web sessions for the current user or all sessions for the main admin."""
    user = get_current_user(request)
    if not user:
        return web.Response(status=401)

    response = await prepare_event_stream(request)

    current_token = request.cookies.get(COOKIE_NAME)
    user_sessions: list[dict[str, Any]] = []
    expired_tokens: list[str] = []
    is_main_admin = int(user["id"]) == ADMIN_USER_ID

    for token, session in list(SERVER_SESSIONS.items()):
        if time.time() > float(session.get("expires", 0)):
            expired_tokens.append(token)
            continue

        session_user_id = int(session.get("id", 0))
        if is_main_admin or session_user_id == int(user["id"]):
            ip_raw = str(session.get("ip", "Unknown"))
            user_sessions.append(
                {
                    "token_prefix": token[:6] + "...",
                    "id": token,
                    "ip": encrypt_for_web(ip_raw),
                    "ua": str(session.get("ua", "Unknown")),
                    "created": float(session.get("created", 0)),
                    "current": token == current_token,
                    "user_id": session_user_id,
                    "user_name": USER_NAMES.get(str(session_user_id), f"ID: {session_user_id}"),
                    "is_mine": session_user_id == int(user["id"]),
                }
            )

    for token in expired_tokens:
        SERVER_SESSIONS.pop(token, None)
    if expired_tokens:
        _save_sessions_to_disk()

    user_sessions.sort(key=lambda item: (not item["current"], not item["is_mine"], item["created"]))
    import json
    payload = json.dumps({"sessions": user_sessions})
    event_str = f"event: sessions_list\ndata: {payload}\n\n"
    await response.write(event_str.encode("utf-8"))

    return response


@routes.post("/api/sessions/revoke")
@routes.post("/sessions/revoke")
async def api_revoke_session(request: web.Request) -> web.StreamResponse:
    """Revoke a specific web session if it belongs to the current user or caller is the main admin."""
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    try:
        data = await decrypt_request_payload(request)
        target_token = decrypt_for_web(data.get("token"))
        if not target_token:
            target_token = str(data.get("token", "")).strip()
        current_token = request.cookies.get(COOKIE_NAME)
        if not target_token:
            return encrypted_json_response({"error": "Token required"}, status=400)
        if target_token == current_token:
            return encrypted_json_response({"error": "Cannot revoke current session"}, status=400)

        session = SERVER_SESSIONS.get(target_token)
        if session is None:
            return encrypted_json_response({"error": "Session not found or access denied"}, status=404)

        if int(user["id"]) == ADMIN_USER_ID or int(session.get("id", 0)) == int(user["id"]):
            SERVER_SESSIONS.pop(target_token, None)
            _save_sessions_to_disk()
            return encrypted_json_response({"status": "ok"})

        return encrypted_json_response({"error": "Session not found or access denied"}, status=404)
    except Exception:
        logging.exception("Failed to revoke session")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/sessions/revoke_all")
@routes.post("/sessions/revoke_all")
async def api_revoke_all_sessions(request: web.Request) -> web.StreamResponse:
    """Revoke all other sessions for the current user."""
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    current_token = request.cookies.get(COOKIE_NAME)
    uid = int(user["id"])
    count = 0
    for token in list(SERVER_SESSIONS.keys()):
        session = SERVER_SESSIONS[token]
        if int(session.get("id", 0)) == uid and token != current_token:
            SERVER_SESSIONS.pop(token, None)
            count += 1

    if count:
        _save_sessions_to_disk()

    return encrypted_json_response({"status": "ok", "revoked_count": count})


@routes.post("/api/settings/password")
async def handle_change_password(request: web.Request) -> web.StreamResponse:
    """Allow the main admin to change the current password from settings."""
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)
    if int(user["id"]) != ADMIN_USER_ID:
        return encrypted_json_response({"error": "Main Admin only"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        current_password = decrypt_for_web(data.get("current_password"))
        new_password = decrypt_for_web(data.get("new_password"))

        if not check_user_password(ADMIN_USER_ID, current_password):
            return encrypted_json_response({"error": "Wrong password"}, status=400)
        if not isinstance(new_password, str) or len(new_password) < 8:
            return encrypted_json_response({"error": "Password must be at least 8 characters"}, status=400)

        new_hash = PasswordHasher().hash(new_password)
        current_user = ALLOWED_USERS.get(ADMIN_USER_ID, {"group": "admins"})
        if isinstance(current_user, str):
            ALLOWED_USERS[ADMIN_USER_ID] = {"group": current_user, "password_hash": new_hash}
        else:
            current_user["password_hash"] = new_hash
            ALLOWED_USERS[ADMIN_USER_ID] = current_user

        await save_users_async()
        return encrypted_json_response({"status": "ok"})
    except Exception:
        logging.exception("Password change failed")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/health")
@routes.get("/api/health/")
async def handle_api_health(request: web.Request) -> web.Response:
    """Lightweight public health endpoint for connection and restart diagnosis."""
    from .. import shared_state
    return web.json_response({
        "status": "ok",
        "restarting": bool(getattr(shared_state, "IS_RESTARTING", False)),
        "time": time.time(),
    })


@routes.get("/api/auth/status")
@routes.get("/api/auth/status/")
async def handle_api_auth_status(request: web.Request) -> web.Response:
    """Check if the caller's session is still authenticated and valid."""
    user = get_current_user(request)
    if not user:
        return web.json_response(
            {"authenticated": False, "reason": "expired"},
            status=401,
        )
    response = web.json_response({
        "authenticated": True,
        "id": user["id"],
        "role": user.get("role", "users"),
    })
    _set_csrf_cookie(response, request)
    return response


__all__ = [
    "CSRF_TOKENS",
    "RESET_TOKENS",
    "SERVER_SESSIONS",
    "generate_csrf_token",
    "get_current_user",
    "handle_login_password",
    "handle_login_request",
    "handle_logout",
    "handle_magic_login",
    "handle_reset_confirm",
    "handle_reset_request",
    "handle_telegram_auth",
    "is_default_password_active",
    "routes",
    "verify_csrf_token",
]
