import logging
from contextlib import closing
import hashlib
import hmac
import json
import re
import sqlite3
import time
from datetime import timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

TZ = timezone(timedelta(hours=5))
ROOT = Path(__file__).resolve().parent
logger = logging.getLogger("realgo.web")
import realgo as rg
import review_flow


def init_db(db):
    rg.init_db(db)
    review_flow.init_db(db)


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def telegram_user(init_data, token):
    if not init_data or not token:
        return None
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, max_num_fields=20)
        fields = dict(pairs)
        if len(fields) != len(pairs):
            return None
        claimed = fields.pop("hash")
        message = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        secret = hmac.digest(b"WebAppData", token.encode(), "sha256")
        expected = hmac.new(secret, message.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, claimed):
            return None
        age = time.time() - int(fields["auth_date"])
        if not -30 <= age <= 3600:
            return None
        user = json.loads(fields["user"])["id"]
        return user if type(user) is int and user > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def serve(db_path, token, port, public):
    static = {
        **{f"/{name}.jpg": (f"{name}.jpg", "image/jpeg") for name in rg.COVERS},
        "/": ("index.html", "text/html; charset=utf-8"),
        "/credits.html": ("credits.html", "text/html; charset=utf-8"),
        "/style.css": ("style.css", "text/css; charset=utf-8"),
        "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def log_request(self, code="-", size="-"):
            route = urlsplit(self.path).path
            if route in static or route in (
                "/api/scenario",
                "/api/session",
                "/api/report",
                "/api/plan",
                "/api/reviews",
                "/api/unlock",
                "/api/chat",
                "/api/reset",
                "/api/place",
                "/api/withdraw",
                "/api/locate",
            ):
                logger.info("%s %s · %s", self.command, route, code)

        def reply(self, status, payload, mime="application/json; charset=utf-8"):
            if not isinstance(payload, bytes):
                payload = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(payload)

        def user(self):
            verified = telegram_user(self.headers.get("X-Telegram-Init-Data"), token)
            if verified is not None:
                return verified
            direct = self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"} and not any(
                h in self.headers for h in ("X-Forwarded-For", "CF-Ray", "Forwarded")
            )
            if direct and not self.headers.get("X-Telegram-Init-Data"):
                return 0
            return None

        def do_GET(self):
            self.handle_api()

        def do_POST(self):
            self.handle_api()

        def handle_api(self):
            try:
                url = urlsplit(self.path)
                path = url.path
                get = self.command == "GET"
                if get and path in static:
                    filename, mime = static[path]
                    return self.reply(200, (ROOT / "web" / filename).read_bytes(), mime)
                user = self.user()
                if user is None:
                    if path == "/api/session":
                        return self.reply(200, dict(ready=False))
                    return self.reply(403, dict(error="Telegramdan qayta oching."))
                with closing(connect(db_path)) as db:
                    if get:
                        if path == "/api/session":
                            result = rg.session(db, user)
                        elif path == "/api/earnings":
                            after = int(dict(parse_qsl(url.query)).get("after", "-1"))
                            result = rg.earnings(db, user, after)
                        elif path == "/api/place":
                            pid = int(dict(parse_qsl(url.query)).get("id", "0"))
                            result = rg.detail(db, user, pid)
                        elif re.fullmatch("/api/media/[0-9]{1,15}", path):
                            k, raw = rg.media_file(db, user, int(path.split("/")[-1]))
                            return self.reply(200, raw, "image/jpeg" if k == "photo" else "video/mp4")
                        else:
                            return self.reply(404, dict(error="Topilmadi."))
                    else:
                        length = int(self.headers.get("Content-Length", "0"))
                        limit = 26 * 1024 * 1024 if path == "/api/reviews" else 8192
                        if (
                            not 0 < length <= limit
                            or self.headers.get_content_type() != "application/json"
                        ):
                            return self.reply(400, dict(error="So‘rov hajmi yoki formati xato."))
                        data = json.loads(self.rfile.read(length))
                        if not isinstance(data, dict):
                            raise TypeError
                        pid = data.get("id")
                        if path == "/api/locate":
                            result = rg.locate(
                                db, user, data.get("lat"), data.get("lon"), data.get("accuracy")
                            )
                        elif path == "/api/reviews":
                            saved = rg.save_review(db, user, data)
                            result = dict(rg.session(db, user), savedId=saved)
                        elif path == "/api/withdraw":
                            result = rg.withdraw(db, user)
                        elif path == "/api/plan":
                            result = rg.plan(db, pid, data.get("people"), data.get("budget", 0))
                        elif path == "/api/chat":
                            result = dict(answer=rg.chat(db, user, pid, data.get("question")))
                        elif path in ("/api/unlock", "/api/reset"):
                            if path == "/api/unlock":
                                rg.unlock(db, user, pid, data.get("version"))
                            else:
                                rg.reset(db, user, pid)
                            result = rg.detail(db, user, pid)
                        else:
                            return self.reply(404, dict(error="Topilmadi."))
                    return self.reply(200, result)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except ValueError as e:
                self.reply(400, dict(error=str(e)[:150]))
            except (TypeError, OverflowError, KeyError):
                self.reply(400, dict(error="Ma’lumotlarni tekshiring."))
            except Exception as e:
                logger.error("So‘rov xatosi · %s", type(e).__name__)
                self.reply(500, dict(error="Qayta urinib ko‘ring."))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
