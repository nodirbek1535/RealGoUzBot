import argparse
import logging
import signal
import math
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import realgo as rg
import showcase
from review_flow import ReviewForm, keys
from transport import ApiError, configure_logging, poll, telegram_api
from tunnel import QuickTunnel

log = logging.getLogger("realgo")


def send_receipts(db, api):
    """Send author receipts after purchase commit. Delivery never changes the balance."""
    pending = db.execute(
        """
        SELECT n.uid,n.sale,n.tries,w.title,w.amount,w.ts
        FROM rg_notices n JOIN rg_wallet w ON w.uid=n.uid AND w.sale=n.sale
        WHERE n.due<=? ORDER BY n.sale LIMIT 20""",
        (time.time(),),
    ).fetchall()
    for uid, sale, tries, title, amount, ts in pending:
        balance = rg.wallet(db, uid)["balance"]
        message = (
            f"+{rg.money(amount)} sandiqqa tushdi\n\n"
            f"«{title}» sharhlari xarid qilindi.\n{rg.fmt(ts)} · Toshkent vaqti\n"
            f"Sinov balansi · {rg.money(balance)}"
        )
        try:
            api(
                "sendMessage",
                chat_id=uid,
                text=message,
                reply_markup=keys([("Sandig‘im", "wallet"), ("Sharhlarim", "my_reviews")]),
            )
        except ApiError as exc:
            log.warning("Ulush xabari yuborilmadi · %s", exc.code)
            if tries < 3 and exc.code not in (400, 403):
                with db:
                    db.execute(
                        "UPDATE rg_notices SET tries=tries+1,due=? WHERE uid=? AND sale=?",
                        (int(time.time()) + max(5 * 4**tries, exc.retry_after), uid, sale),
                    )
                continue
        with db:
            db.execute("DELETE FROM rg_notices WHERE uid=? AND sale=?", (uid, sale))


def receipt_worker(path, api, stop):
    db = showcase.connect(path)
    try:
        while not stop.wait(2):
            try:
                send_receipts(db, api)
            except (sqlite3.Error, OSError) as error:
                log.warning("Ulush xabari · %s", type(error).__name__)
    finally:
        db.close()


class Bot:
    def __init__(self, db, api, agents, location=None, now=time.time, app_url=""):
        self.db = db
        self.db.row_factory = sqlite3.Row
        showcase.init_db(self.db)
        self.api = api
        self.agents = set(agents)
        self.location = location
        self.now = now
        self.app_url = app_url
        self.tunnel = None
        self.review = ReviewForm(self.db, self.api, self.say)
        self.photos = {}

    def say(self, user, text, keyboard=None):
        data = {"chat_id": user, "text": text}
        if keyboard:
            data["reply_markup"] = keyboard
        self.api("sendMessage", **data)

    def picture(self, user, filename, caption, keyboard):
        photo = self.photos.get(filename, showcase.ROOT / "web" / filename)
        try:
            result = self.api(
                "sendPhoto", chat_id=user, photo=photo, caption=caption, reply_markup=keyboard
            )
            if result and result.get("photo"):
                self.photos[filename] = result["photo"][-1]["file_id"]
        except (ApiError, OSError) as error:
            self.photos.pop(filename, None)
            log.warning("Surat yuborilmadi (%s), matn yuborilyapti.", type(error).__name__)
            self.say(user, caption, keyboard)

    def home(self, user):
        rows = [
            [("Maskanlar va sharhlar", "showcase")],
            [("Sharh yozish", "leave_review"), ("Sharhlarim", "my_reviews")],
            [("Sandiq", "wallet"), ("Qidirish", "search")],
        ]
        keyboard = keys(*rows)
        url = self.app_url
        if self.tunnel and self.tunnel.ready.is_set():
            url = self.tunnel.url
        if url:
            keyboard["inline_keyboard"].insert(
                0, [dict(text="RealGo ilovasini ochish  ↗", web_app=dict(url=url))]
            )
        elif self.tunnel:
            keyboard["inline_keyboard"].insert(
                0, [dict(text="Ilovaga ulanish  ↻", callback_data="check_app")]
            )
        self.picture(
            user,
            "trail.jpg",
            "RealGo  /  O‘zbekiston\n\nBorishdan oldin mehmonlar fikrini o‘qing, xarajatni hisoblang yoki o‘z tajribangizni ulashing.\n\nSharh yozing. 24 soat ichidagi har yangi xariddan sinov sandig‘ingizga 4 000 so‘mgacha ulush tushishi mumkin. 24 soat o‘tgach, sharh hammaga bepul ochiladi.",
            keyboard,
        )

    def catalog(self, user, page=0, search=""):
        places = rg.places(self.db, user, search)
        rows = [
            [(p["name"] + "  ·  " + p["category"], f"place:{p['id']}")] for p in places[page : page + 10]
        ]
        if not search and len(places) > page + 10:
            rows.append([("Keyingi 10 ta", f"list:{page + 10}")])
        rows.append([("Qidirish", "search"), ("Bosh sahifa", "home")])
        self.say(
            user,
            f"{len(places)} ta maskan  /  Manzil tanlang" if places else "Topilmadi. Boshqa nom yozing.",
            keys(*rows),
        )

    def place(self, user, i):
        p = rg.info(self.db, user, i)
        amount = rg.money(p["average"]) if p["average"] else "—"
        caption = (
            f"{p['name']}  ·  {p['area']}\n{p['category']}\n\n{p['description']}\n\n"
            f"★ {p['rating'] or '—'}   ·   {p['count']} sharh   ·   {p['photos']} surat   ·   {p['videos']} video\n"
            f"Bir kishiga  {amount}\nOxirgi sharh  {p['latest'] or '—'}"
        )
        caption += f"\n\nSharh yozsangiz, yangi xariddan taxminan {rg.money(p['reward']['share'])} ulush olishingiz mumkin. Sinov hisobi · 24 soat."
        if p["sample"]:
            caption += "\n\nNamunaviy maskan va tasvir · Wikimedia Commons"
        rows = []
        if p["freeCount"]:
            rows.append([(f"Bepul sharhlar  ·  {p['freeCount']} ta", f"free:{i}")])
        if p["freshCount"]:
            rows.append(
                [
                    (f"Yangi sharhlar  ·  {p['freshCount']} ta", f"report:{i}")
                    if p["opened"]
                    else (f"{p['freshCount']} ta yangi sharh  ·  5 000 so‘m", f"pay:{i}")
                ]
            )
        rows += [
            [("Safar rejasi", f"plan:{i}"), ("Sharh yozish", f"write:{i}")],
            [("Barcha maskanlar", "showcase")],
        ]
        kb = keys(*rows)
        url = self.app_url or (self.tunnel.url if self.tunnel and self.tunnel.ready.is_set() else "")
        if p["sample"] and url:
            kb["inline_keyboard"].append(
                [dict(text="Surat manbalari", url=url.rstrip("/") + "/credits.html")]
            )
        if p["image"]:
            self.picture(user, p["image"][1:], caption, kb)
        else:
            self.say(user, caption, kb)

    def public_reviews(self, user, i, page=0):
        data = rg.detail(self.db, user, i)
        reviews = data["publicReviews"]
        lines = [
            data["place"]["name"] + "  /  Bepul sharhlar",
            "Bu sharhlar 24 soatdan oldin yozilgan. Hozirgi sharoit o‘zgargan bo‘lishi mumkin.",
        ]
        buttons = []
        for r in reviews[page : page + 3]:
            lines.append(self.row(r))
            if r["media"]:
                buttons.append([("Ilovalar · " + r["topic"], f"media:{i}:{r['id']}")])
        if page + 3 < len(reviews):
            buttons.append([("Keyingi sharhlar", f"free:{i}:{page + 3}")])
        buttons.append([("Maskanga qaytish", f"place:{i}")])
        self.say(user, "\n\n".join(lines), keys(*buttons))

    def report(self, user, i, page=0):
        data = rg.detail(self.db, user, i)
        report = data["report"]
        if not report:
            return self.place(user, i)
        entries = report["reviews"]
        lines = [data["place"]["name"] + "  /  Sharhlar"]
        if not page:
            lines.extend([report["summary"], report["split"]])
        rows = []
        for index, r in enumerate(entries[page : page + 3], page):
            lines.append(self.row(r))
            if r["media"]:
                rows.append([("Ilovalarni ko‘rish · " + r["topic"], f"media:{i}:{r['id']}")])
        if page + 3 < len(entries):
            rows.append([("Keyingi sharhlar  →", f"report:{i}:{page + 3}")])
        rows.extend(
            [
                [("Savol berish", f"chat:{i}"), ("Safar rejasi", f"plan:{i}")],
                [("Maskanga qaytish", f"place:{i}"), ("Bosh sahifa", "home")],
            ]
        )
        self.say(user, "\n\n".join(lines), keys(*rows))

    def row(self, r):
        source = " · Namuna" if r["sample"] else ""
        return f"{r['date']} · {r['author']}{source}\n{r['topic']}  ★ {r['score']}\n{r['body']}"

    def media(self, user, r):
        if r is None:
            raise ValueError("Sharh topilmadi yoki hali ochilmagan.")
        for m in r["media"]:
            if m["url"].startswith("/api/"):
                kind, data = rg.media_file(self.db, user, int(m["url"].split("/")[-1]))
                self.api("sendPhoto" if kind == "photo" else "sendVideo", chat_id=user, **{kind: data})
            else:
                self.picture(
                    user,
                    m["url"][1:],
                    "Namunaviy tasvir · Wikimedia Commons",
                    keys([("Maskanlar", "showcase")]),
                )

    def wallet(self, user):
        w = rg.wallet(self.db, user)
        text = f"Sandiq  /  {rg.money(w['balance'])}\n\nSotuvlar  {w['sold']}\nKutilmoqda  {rg.money(w['pending'])}\nYechish chegarasi  {rg.money(w['threshold'])}"
        for h in w["history"][:6]:
            text += f"\n{h['date']} · {h['title']} · {rg.money(h['amount'])}"
        text += (
            "\n\n"
            + (
                "Yechish chegarasigacha " + rg.money(w["threshold"] - w["balance"]) + " qoldi. "
                if w["balance"] < w["threshold"]
                else ""
            )
            + "Sinov balansi. Kartaga pul o‘tkazilmaydi."
        )
        self.say(
            user,
            text,
            keys(
                [("Sharh yozish", "leave_review")],
                [("Yechish so‘rovi", "withdraw")],
                [("Bosh sahifa", "home")],
            ),
        )

    def estimate(self, user, i, text):
        parts = [s.replace(" ", "") for s in text.split(",")]
        if len(parts) > 2 or not all(re.fullmatch("[0-9]{1,12}", x) for x in parts):
            raise ValueError("Kishilar soni va jami byudjetni vergul bilan yozing. Masalan, 4, 800000")
        p = rg.plan(self.db, i, int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)
        lines = [f"{rg.venue(self.db, i)['name']}  /  {p['people']} kishi"]
        if p["total"]:
            lines.extend(
                [
                    "Bir kishiga  " + rg.money(p["average"]),
                    "Jami  " + rg.money(p["total"]),
                    "Oraliq  " + rg.money(p["min"]) + " – " + rg.money(p["max"]),
                    str(p["count"]) + " ta " + ("namunaviy " if p["sample"] else "") + "xarajat asosida",
                ]
            )
        for k, label in zip(rg.FIELDS, ["Yo‘l", "Ovqat", "Kirish", "Tunash", "Boshqa"]):
            if p["costs"].get(k):
                lines.append(label + "  " + rg.money(p["costs"][k]))
        lines += ["", p["advice"], ""] + [f"{j}. {s}" for j, s in enumerate(p["steps"], 1)]
        kb = keys([("Qayta hisoblash", f"plan:{i}"), ("Orqaga", f"place:{i}")])
        kb["inline_keyboard"].insert(
            0,
            [dict(text="Hududgacha yo‘l  ↗" if i in rg.SAMPLES else "Taxminiy yo‘l  ↗", url=p["mapUrl"])],
        )
        self.say(user, "\n".join(lines), kb)

    def action(self, user, action):
        db = self.db
        if action.startswith("rv:"):
            return self.review.handle(user, action=action)
        if rg.get_step(db, user).startswith("review:"):
            self.review.cancel(user)
            self.say(user, "Avvalgi shakl yopildi.", {"remove_keyboard": True})
        rg.set_step(db, user, "")
        cmd, _, arg = action.partition(":")
        v, _, extra = arg.partition(":")
        i = int(v) if v.isdigit() else 1
        back = keys([("Bosh sahifa", "home")])
        if cmd in ("showcase", "list", "preview"):
            self.catalog(user, i if v else 0)
        elif cmd in ("leave_review", "write", "agent"):
            self.review.start(user, i if v else None)
        elif cmd == "place":
            self.place(user, i)
        elif cmd == "free":
            self.public_reviews(user, i, int(extra or 0))
        elif cmd in ("pay", "checkout", "unlock_report"):
            p = rg.info(db, user, i)
            if not p["freshCount"]:
                return self.place(user, i)
            own = (
                "\n\nBu yerda o‘z sharhingiz bor. O‘z xaridingiz uchun ulush berilmaydi."
                if p["hasOwnReview"]
                else ""
            )
            self.say(
                user,
                f"{p['name']} · {p['freshCount']} ta yangi sharh\n\nHar bir sharh yozilganidan 24 soat o‘tib hammaga bepul ochiladi.\n24 soatlik kirish  ·  5 000 so‘m\nSinov to‘lovi. Haqiqiy pul yechilmaydi.{own}",
                keys([("Tasdiqlash", f"buy:{i}:{p['version']}")], [("Orqaga", f"place:{i}")]),
            )
        elif cmd in ("buy", "report"):
            if cmd == "buy":
                rg.unlock(db, user, i, extra)
            self.report(user, i, int(extra) if cmd == "report" and extra else 0)
        elif cmd == "media":
            detail = rg.detail(db, user, i)
            visible = detail["publicReviews"] + (detail["report"] or {}).get("reviews", [])
            self.media(user, next((r for r in visible if r["id"] == int(extra)), None))
        elif cmd == "myfile":
            self.media(user, next((r for r in rg.mine(db, user) if r["id"] == i), None))
        elif cmd == "my_reviews":
            reviews = rg.mine(db, user)
            start = i if v else 0
            lines = ["Sharhlarim  ·  " + str(len(reviews))]
            rows = []
            for r in reviews[start : start + 3]:
                lines.append(
                    "\n".join(
                        filter(
                            None,
                            [
                                r["placeName"],
                                self.row(r),
                                r["rewardStatus"],
                                r.get("venueIncome"),
                                r.get("incomeNote"),
                            ],
                        )
                    )
                )
                if r["media"]:
                    rows.append([("Media · " + r["placeName"], f"myfile:{r['id']}")])
            if len(reviews) > start + 3:
                rows.append([("Keyingi", f"my_reviews:{start + 3}")])
            self.say(
                user,
                "\n\n".join(lines),
                keys(
                    *rows,
                    [("Sandig‘im", "wallet")],
                    [("Sharh yozish", "leave_review"), ("Bosh sahifa", "home")],
                ),
            )
        elif cmd in ("wallet", "balance", "withdraw"):
            if cmd == "withdraw":
                self.say(user, rg.withdraw(db, user)["message"])
            self.wallet(user)
        elif cmd in ("search", "plan", "chat"):
            rg.set_step(db, user, f"{cmd}:{i}")
            self.say(
                user,
                dict(
                    search="Manzil nomi, hudud yoki xizmatni yozing.",
                    plan="Necha kishi borasiz? Jami byudjetni ham verguldan keyin yozishingiz mumkin.\n\nMasalan, 4, 800000",
                    chat="Sharhlar bo‘yicha savol yozing. Masalan, puliga arziydimi?",
                )[cmd],
                back,
            )
        else:
            self.home(user)

    def update(self, update):
        cb = update.get("callback_query", {})
        msg = cb.get("message") or update.get("message") or {}
        chat = msg.get("chat", {})
        if chat.get("type") != "private":
            return
        user = chat["id"]
        if cb and cb["from"]["id"] != user:
            return
        try:
            if cb:
                return self.action(user, cb.get("data", ""))
            text = msg.get("text", "").strip()
            if text.startswith("/"):
                cmd = text.split()[0].split("@")[0]
                return self.action(
                    user,
                    {
                        "/review": "leave_review",
                        "/wallet": "wallet",
                        "/places": "showcase",
                        "/reviews": "my_reviews",
                    }.get(cmd, "home"),
                )
            step, _, arg = rg.get_step(self.db, user).partition(":")
            if step == "review":
                return self.review.handle(user, message=msg)
            if step == "plan":
                self.estimate(user, int(arg), text)
            elif step == "chat":
                self.say(
                    user,
                    rg.chat(self.db, user, int(arg), text),
                    keys([("Sharhlarga qaytish", "report:" + arg)]),
                )
            elif step == "search":
                self.catalog(user, search=text)
            else:
                self.home(user)
        except ValueError as e:
            self.say(user, str(e), keys([("Maskanlar", "showcase"), ("Bosh sahifa", "home")]))


def demo():
    db = sqlite3.connect(":memory:")
    showcase.init_db(db)
    for p in rg.places(db, 0):
        print(p["name"], p["count"], rg.money(p["average"]))
    db.close()


def main():
    parser = argparse.ArgumentParser(description="RealGo")
    parser.add_argument("--demo", action="store_true", help="Tokensiz terminal namoyishi")
    parser.add_argument(
        "--mini-app", action="store_true", help="Vaqtinchalik HTTPS tunnelni ishga tushirish"
    )
    args = parser.parse_args()
    if args.demo:
        demo()
        return
    env_file = showcase.ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    token = os.environ.get("BOT_TOKEN", "")
    raw_agents = os.environ.get("AGENT_IDS", "")
    app_url = os.environ.get("MINI_APP_URL", "")
    if token and not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        parser.error(".env ichidagi BOT_TOKEN formatini tekshiring.")
    if app_url and (urlsplit(app_url).scheme != "https" or not urlsplit(app_url).hostname):
        parser.error("MINI_APP_URL ochiq HTTPS manzil bo‘lishi kerak.")
    try:
        agents = {int(item) for item in raw_agents.split(",")} if raw_agents else set()
        port = int(os.environ.get("WEB_PORT", "8000"))
        if not 1 <= port <= 65535:
            raise ValueError
        lat = os.environ.get("VENUE_LAT")
        lon = os.environ.get("VENUE_LON")
        if (lat is None) != (lon is None):
            raise ValueError
        location = (
            (float(lat), float(lon), float(os.environ.get("VENUE_RADIUS_M", "200"))) if lat else None
        )
        if location and not (
            -90 <= location[0] <= 90
            and -180 <= location[1] <= 180
            and math.isfinite(location[2])
            and location[2] > 0
        ):
            raise ValueError
    except ValueError:
        parser.error("AGENT_IDS, WEB_PORT yoki maskan koordinatalarini tekshiring.")
    db_path = Path(os.environ.get("BOT_DB", "dalil.sqlite3")).expanduser()
    if not db_path.is_absolute():
        db_path = showcase.ROOT / db_path
    configure_logging(showcase.ROOT)
    db = sqlite3.connect(db_path)
    showcase.init_db(db)
    tunnel = QuickTunnel(showcase.ROOT, port) if token and args.mini_app and not app_url else None
    try:
        web = showcase.serve(db_path, token, port, public=bool(app_url or tunnel))
    except OSError as error:
        log.error(
            "Server ishga tushmadi (%s). %d-portni tekshiring. "
            "Avval eski botni VS Code’da Stop bilan to‘xtating.",
            error,
            port,
        )
        db.close()
        return
    log.info("Mini App · http://127.0.0.1:%s", port)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    stop_receipts = threading.Event()
    try:
        if not token:
            log.info("BOT_TOKEN bo‘sh. Brauzerda mahalliy namoyish ishlayapti.")
            threading.Event().wait()
        else:
            api = telegram_api(token)
            bot = Bot(db, api, agents, location, app_url=app_url)
            bot.tunnel = tunnel
            if tunnel:
                tunnel.start()
            elif not app_url:
                log.info("Telegram Mini App uchun python3 bot.py --mini-app ni ishga tushiring.")
            threading.Thread(
                target=receipt_worker, args=(db_path, api, stop_receipts), daemon=True
            ).start()
            poll(bot, api)
    except KeyboardInterrupt:
        log.info("RealGo to‘xtatildi.")
    finally:
        stop_receipts.set()
        if tunnel:
            tunnel.close()
        web.shutdown()
        web.server_close()
        db.close()


if __name__ == "__main__":
    main()
