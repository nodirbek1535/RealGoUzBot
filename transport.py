"""Telegram transport and diagnostics for a single local polling process."""

import json
import logging
import re
import secrets
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


log = logging.getLogger("realgo.telegram")
POLL_SECONDS = 12
MAX_PHOTO_BYTES = 1_572_864
MAX_VIDEO_BYTES = 12 * 1024 * 1024
MEDIA_LIMITS = {"photo": MAX_PHOTO_BYTES, "video": MAX_VIDEO_BYTES}


def configure_logging(root: Path):
    folder = root / "logs"
    folder.mkdir(exist_ok=True)
    logfile = RotatingFileHandler(
        folder / "realgo.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(), logfile],
        force=True,
    )


class ApiError(Exception):
    def __init__(self, message, code=0, retry_after=0):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


def _api_error(method, code, payload):
    # Telegram's raw descriptions can contain user input or a rejected URL.
    # Convert known reasons to safe messages instead of logging the response.
    description = str(payload.get("description", "")).lower()
    hints = {
        400: "Telegram so‘rovni qabul qilmadi.",
        401: ".env ichidagi BOT_TOKEN qiymatini tekshiring.",
        403: "Botga ushbu amalni bajarish taqiqlangan.",
        404: "Bot tokeni va API metodini tekshiring.",
        409: "Boshqa bot nusxasi yoki webhook faol. Bitta nusxani ishga tushiring.",
        429: "Telegram so‘rovlar sonini chekladi.",
    }
    hint = hints.get(code, "Telegram xizmatidan javob olishda xato.")
    if "query is too old" in description or "query id is invalid" in description:
        hint = "Tugmani tasdiqlash muddati tugagan yoki so‘rov ID si yaroqsiz."
    elif "webhook" in description:
        hint = "Webhook faol. Lokal polling uchun webhook sozlamasini tekshiring."
    elif "web app url" in description or "button_url_invalid" in description:
        hint = "Mini App HTTPS manzilini tekshiring."
    elif "can't parse entities" in description:
        hint = "Xabardagi formatlash teglarini tekshiring."
    elif "button_data_invalid" in description:
        hint = "Tugma ma’lumoti hajmi yoki formati xato."
    elif "message is not modified" in description:
        hint = "Xabar allaqachon yangilangan."
    retry = payload.get("parameters", {}).get("retry_after", 0)
    return ApiError(f"{method} HTTP {code} · {hint}", code, retry)


def _multipart(data):
    boundary = secrets.token_hex(24)
    parts = []
    for key, value in data.items():
        header = f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"'
        if key in MEDIA_LIMITS and isinstance(value, (Path, bytes)):
            if key == "video":
                header += '; filename="realgo.mp4"\r\nContent-Type: video/mp4'
            else:
                header += '; filename="realgo.jpg"\r\nContent-Type: image/jpeg'
            content = value.read_bytes() if isinstance(value, Path) else value
        else:
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            content = text.encode()
        parts.extend([(header + "\r\n\r\n").encode(), content, b"\r\n"])
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def telegram_api(token):
    def call(method, **data):
        if any(isinstance(data.get(field), (Path, bytes)) for field in MEDIA_LIMITS):
            body, content_type = _multipart(data)
        else:
            body, content_type = json.dumps(data).encode(), "application/json"
        request = Request(
            f"https://api.telegram.org/bot{token}/{method}", body, {"Content-Type": content_type}
        )
        timeout = {"getUpdates": POLL_SECONDS + 15, "answerCallbackQuery": 4,
                   "sendVideo": 45}.get(method, 15)
        try:
            try:
                with urlopen(request, timeout=timeout) as response:
                    payload = json.load(response)
            except HTTPError as error:
                with error:
                    try:
                        payload = json.load(error)
                    except ValueError:
                        payload = {}
                raise _api_error(method, error.code, payload) from None
        except (OSError, HTTPException, ValueError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                hint = "Telegramdan javob kutish vaqti tugadi."
            elif isinstance(reason, ssl.SSLCertVerificationError):
                hint = "TLS sertifikati tekshiruvi o‘tmadi. Tizim vaqti va sertifikatlarni tekshiring."
            elif isinstance(reason, socket.gaierror):
                hint = "Telegram manzili aniqlanmadi. Internet va DNS sozlamalarini tekshiring."
            else:
                hint = f"Aloqa xatosi ({type(reason).__name__})."
            raise ApiError(f"{method} · {hint}") from None
        if not payload.get("ok"):
            raise _api_error(method, payload.get("error_code", 0), payload)
        return payload["result"]

    def download(file_path, kind="photo"):
        limit = MEDIA_LIMITS[kind]
        suffix = r"\.mp4" if kind == "video" else r"\.jpe?g"
        if not re.fullmatch(r"[A-Za-z0-9_/-]+" + suffix, file_path, re.IGNORECASE):
            raise ApiError("JPEG surat yoki MP4 video yuboring.")
        try:
            timeout = 45 if kind == "video" else 15
            with urlopen(f"https://api.telegram.org/file/bot{token}/{file_path}", timeout=timeout) as file:
                contents = file.read(limit + 1)
        except (OSError, HTTPException):
            raise ApiError("Faylni yuklashda aloqa uzildi. Qayta urinib ko‘ring.") from None
        if len(contents) > limit:
            raise ApiError("Surat 1,5 MB, video 12 MB gacha bo‘lishi kerak.")
        if kind == "video" and contents[4:8] != b"ftyp":
            raise ApiError("MP4 video yuboring.")
        if kind == "photo" and not (contents.startswith(b"\xff\xd8\xff") and contents.endswith(b"\xff\xd9")):
            raise ApiError("JPEG suratni qayta yuboring.")
        return contents

    call.download = download
    return call


def download_media(api, file_id, kind):
    if kind not in MEDIA_LIMITS:
        raise ApiError("JPEG surat yoki MP4 video yuboring.")
    info = api("getFile", file_id=file_id)
    if info.get("file_size", 0) > MEDIA_LIMITS[kind]:
        raise ApiError("Surat 1,5 MB, video 12 MB gacha bo‘lishi kerak.")
    path = info.get("file_path", "")
    return api.download(path, kind) if kind == "video" else api.download(path)


def download_photo(api, file_id):
    return download_media(api, file_id, "photo")


def _acknowledge(api, query_id):
    try:
        api("answerCallbackQuery", callback_query_id=query_id)
    except ApiError as error:
        log.warning("%s Tugma amali alohida bajariladi.", error)


def _load_offset(db, bot_id):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS polling_offsets (
            bot_id INTEGER PRIMARY KEY, next_id INTEGER NOT NULL, last_update INTEGER NOT NULL
        )""")
    # Telegram can start a new sequence after a week without updates.
    row = db.execute(
        "SELECT next_id FROM polling_offsets WHERE bot_id = ? AND last_update > ?",
        (bot_id, int(time.time()) - 7 * 86400),
    ).fetchone()
    return row[0] if row else 0


def _dispatch(bot, update):
    kind = "tugma" if "callback_query" in update else "xabar"
    start = time.monotonic()
    try:
        bot.update(update)
    except ApiError as error:
        log.warning("Telegram %s · %s", kind, error)
    except Exception as error:
        # Keep serving other users without writing chat data or exceptions containing URLs.
        frame = error.__traceback__
        while frame.tb_next:
            frame = frame.tb_next
        log.error("Telegram %s · %s (%s, qator %d)", kind, type(error).__name__,
                  frame.tb_frame.f_code.co_name, frame.tb_lineno)
    else:
        log.info("Telegram %s · %.2f s", kind, time.monotonic() - start)


def poll(bot, api):
    """Serve Telegram updates on the calling thread, which owns bot.db."""
    bot_id = None
    delay = 1
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="callback") as workers:
        while True:
            try:
                if bot_id is None:
                    identity = api("getMe")
                    if api("getWebhookInfo").get("url"):
                        log.error("Webhook faol. Lokal polling uchun avval webhookni o‘chiring.")
                        return
                    bot_id = identity["id"]
                    offset = _load_offset(bot.db, bot_id)
                    log.info("Telegram ulandi. Bot xabarlar va tugmalarni kutmoqda.")
                updates = api("getUpdates", offset=offset, timeout=POLL_SECONDS,
                              allowed_updates=["message", "callback_query"])
                delay = 1
            except ApiError as error:
                if error.code in (401, 403, 404, 409):
                    log.error("%s", error)
                    return
                wait = max(delay, error.retry_after)
                log.warning("%s %s soniyadan keyin qayta ulanadi.", error, wait)
                time.sleep(wait)
                delay = min(delay * 2, 30)
                continue

            # A slow photo upload or expired acknowledgement must not prevent
            # other button presses in the same batch from being acknowledged.
            for update in updates:
                callback = update.get("callback_query")
                if callback:
                    workers.submit(_acknowledge, api, callback["id"])
            for update in updates:
                _dispatch(bot, update)
                offset = update["update_id"] + 1
                with bot.db:
                    bot.db.execute("INSERT OR REPLACE INTO polling_offsets VALUES (?, ?, ?)",
                                   (bot_id, offset, int(time.time())))
