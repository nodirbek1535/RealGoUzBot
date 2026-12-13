"""Guided Telegram reviews. The location ticket, not the coordinates, lives in the draft."""

import json
import logging
import re
import secrets
import time

import realgo
from transport import ApiError, MEDIA_LIMITS, download_media


log = logging.getLogger("realgo.review")
CANCEL = "Bekor qilish"
CATEGORIES = (
    "Kafe",
    "Restoran",
    "Mehmonxona",
    "Dam olish",
    "Sayilgoh",
    "Muzey",
    "Sport",
    "Savdo",
    "Transport",
    "Xizmat",
    "Boshqa",
)
TOPICS = ("Xizmat", "Narx", "Taom", "Tozalik", "Sharoit", "Xona", "Navbat", "Yo‘l", "Basseyn", "Boshqa")
COST_FIELDS = ("transport", "food", "entry", "stay", "other")
COST_NAMES = ("Yo‘l", "Ovqat", "Kirish", "Tunash", "Boshqa")
LIFETIME = 45 * 60


def keys(*rows):
    return {
        "inline_keyboard": [
            [{"text": text, "callback_data": action} for text, action in row] for row in rows
        ]
    }


def init_db(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS review_drafts (
            user_id INTEGER PRIMARY KEY, data TEXT NOT NULL, expires INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS review_files (
            id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL,
            file_key TEXT NOT NULL, kind TEXT NOT NULL, data BLOB NOT NULL,
            UNIQUE (user_id, file_key)
        );
    """)
    discard_expired(db)


def discard_expired(db):
    with db:
        db.execute("DELETE FROM review_drafts WHERE expires <= ?", (int(time.time()),))
        db.execute("DELETE FROM review_files WHERE user_id NOT IN (SELECT user_id FROM review_drafts)")


def money(value):
    return f"{value:,}".replace(",", " ") + " so‘m"


def parse_costs(text):
    values = [re.sub(r"\s+", "", item) for item in re.split("[,;\n]", text.strip())]
    if len(values) == 1:
        values = ["0", "0", "0", "0", values[0]]
    if len(values) != 5 or any(not re.fullmatch("[0-9]{1,9}", value) for value in values):
        raise ValueError("Bitta jami summani yozing yoki beshta summani vergul bilan ajrating.")
    costs = dict(zip(COST_FIELDS, map(int, values)))
    if max(costs.values()) > 100_000_000:
        raise ValueError("Har bir xarajat uchun 100 mln so‘mgacha kiriting.")
    return costs


def choices(items):
    buttons = [(item, str(i)) for i, item in enumerate(items)]
    return [buttons[i : i + 2] for i in range(0, len(buttons), 2)]


class ReviewForm:
    def __init__(self, db, api, say):
        self.db = db
        self.api = api
        self.say = say

    def cancel(self, user):
        with self.db:
            self.db.execute("DELETE FROM review_files WHERE user_id = ?", (user,))
            self.db.execute("DELETE FROM review_drafts WHERE user_id = ?", (user,))
        if realgo.get_step(self.db, user).startswith("review:"):
            realgo.set_step(self.db, user, "")

    def start(self, user, venue_id=None):
        discard_expired(self.db)
        self.cancel(user)
        data = {
            "requestId": secrets.token_hex(12),
            "selected": venue_id,
            "expires": int(time.time()) + LIFETIME,
            "costs": dict.fromkeys(COST_FIELDS, 0),
        }
        self.ask(user, data, "location")

    def load(self, user):
        row = self.db.execute(
            "SELECT data FROM review_drafts WHERE user_id = ? AND expires > ?", (user, int(time.time()))
        ).fetchone()
        return json.loads(row[0]) if row else None

    def store(self, user, data):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO review_drafts VALUES (?, ?, ?)",
                (user, json.dumps(data, ensure_ascii=False), data["expires"]),
            )

    def ask(self, user, data, step, warning=""):
        data["step"] = step
        self.store(user, data)
        realgo.set_step(self.db, user, "review:" + step)
        prefix = warning + "\n\n" if warning else ""
        if step == "location":
            keyboard = {
                "keyboard": [
                    [{"text": "📍 Joylashuvni yuborish", "request_location": True}],
                    [{"text": CANCEL}],
                ],
                "resize_keyboard": True,
                "one_time_keyboard": True,
            }
            intro = ""
            if not warning:
                selected = data.get("placeId") or data.get("selected")
                example = (
                    realgo.estimate_text(self.db, user, selected)
                    if selected
                    else f"Masalan, 5 muallif bo‘lsa, sizga har xariddan {money(realgo.share_for(5))}. "
                    f"5 ta xaridda {money(realgo.share_for(5) * 5)}."
                )
                intro = (
                    f"Sharhingizdan ulush oling  ·  Sinov\n\n{example}\n\n"
                    + "\n\n".join(realgo.reward_rules())
                    + "\n\n"
                )
            self.say(
                user,
                prefix
                + intro
                + "Boshlash uchun joylashuvingizni yuboring. Hududni GeoNames orqali aniqlaymiz. "
                "Maskan nomini siz tasdiqlaysiz. "
                "Yangi joy xaritada taxminan ko‘rsatiladi. Faqat ommaviy joyni qo‘shing. Joylashuv 45 daqiqa amal qiladi.",
                keyboard,
            )
            return

        rows = []
        if step == "place":
            prompt = f"📍 {data['area']} · taxminiy hudud\n\nQaysi joydasiz? Nomini yozing yoki ro‘yxatdan tanlang."
            for index, place in enumerate(data["options"]):
                title = place["name"] + (" · namuna" if place["sample"] else "")
                rows.append([(title, str(index))])
            if data.get("typed"):
                rows.append([(f"Yangi joy · {data['typed'][:36]}", "new")])
            if any(place["sample"] for place in data["options"]):
                prompt += "\nNamunaviy maskanlarda GPS mosligi tasdiqlanmaydi."
            rows.append([("Joylashuvni yangilash", "relocate")])
        elif step == "category":
            prompt = f"{data['name']} qaysi turga kiradi?"
            rows = choices(CATEGORIES)
        elif step == "topic":
            prompt = (
                f"{data['name']}  ·  Sinov hisobi\n"
                + realgo.estimate_text(self.db, user, data.get("placeId"))
                + "\n\nKeyingi mehmon nimani oldindan bilsa foydali bo‘lardi?"
            )
            rows = choices(TOPICS)
        elif step == "score":
            prompt = f"{data['topic']} · qanday baholaysiz?\n1 — juda yomon, 5 — a’lo."
            rows = [[(f"{i} ★", str(i)) for i in range(1, 6)]]
        elif step == "text":
            prompt = (
                f"{data['name']} · {data['topic']} · {data['score']}/5\n\n"
                "O‘zingiz ko‘rgan holatni 8–700 belgida yozing. Masalan, qancha kutdingiz "
                "yoki qaysi xizmat uchun alohida pul to‘ladingiz? Ijobiy va salbiy fikr bir xil ulush oladi."
            )
        elif step == "people":
            prompt = "Necha kishi bo‘lib bordingiz? O‘zingizni ham qo‘shing. 1 dan 50 gacha son yozishingiz mumkin."
            rows = [[(str(i), str(i)) for i in range(1, 6)]]
        elif step == "costs":
            prompt = (
                f"{data['people']} kishi uchun jami qancha sarfladingiz?\n\n"
                "Faqat jami summani yozing, masalan 250000. Yoki xarajatlarni quyidagi "
                "tartibda vergul bilan ajratib kiriting.\n\n"
                "Yo‘l, ovqat, kirish, tunash, boshqa\n50000, 140000, 60000, 0, 0\n\n"
                "Summalar so‘mda. Bot bir kishilik xarajatni o‘zi hisoblaydi."
            )
            rows = [[("Xarajatni o‘tkazib yuborish", "skip")]]
        elif step == "media":
            counts = self.file_counts(user)
            prompt = (
                "4 tagacha surat va bitta MP4 video yuborishingiz mumkin. "
                "Har bir surat 1,5 MB, video 12 MB gacha. Albom ham yuborish mumkin.\n\n"
                f"Biriktirildi · {counts['photo']} ta surat, {counts['video']} ta video."
            )
            if sum(counts.values()):
                rows = [[("Ko‘rib chiqish", "done")], [("Fayllarni olib tashlash", "clear")]]
            else:
                rows = [[("Faylsiz davom etish", "done")]]
        elif step == "confirm":
            prompt = self.summary(user, data)
            rows = [
                [("Sharhni e’lon qilish", "submit")],
                [("Matnni tuzatish", "text"), ("Bahoni o‘zgartirish", "score")],
                [("Xarajatlar", "people"), ("Surat va video", "media")],
                [("Joyni o‘zgartirish", "place")],
            ]
        else:
            return self.start(user)
        rows.append([(CANCEL, "cancel")])
        tag = f"rv:{data['requestId'][:8]}:{step}:"
        markup = keys(*[[(label, tag + command) for label, command in row] for row in rows])
        self.say(user, prefix + prompt, markup)

    def file_counts(self, user):
        counts = {"photo": 0, "video": 0}
        counts.update(
            self.db.execute(
                "SELECT kind, COUNT(*) FROM review_files WHERE user_id = ? GROUP BY kind", (user,)
            ).fetchall()
        )
        return counts

    def summary(self, user, data):
        files = self.file_counts(user)
        total = sum(data["costs"].values())
        lines = [
            f"{data['name']} · {data['category']}",
            f"{data['area']} · {data['topic']} · {data['score']}/5",
            "",
            data["body"],
            "",
            f"{data['people']} kishi",
        ]
        if total:
            lines.extend([f"Jami {money(total)}", f"Bir kishiga {money(round(total / data['people']))}"])
            if sum(data["costs"][key] for key in COST_FIELDS[:-1]):
                lines.extend(
                    f"{label} · {money(data['costs'][key])}"
                    for key, label in zip(COST_FIELDS, COST_NAMES)
                    if data["costs"][key]
                )
        if sum(files.values()):
            lines.append(f"{files['photo']} ta surat · {files['video']} ta video")
        if data.get("sample"):
            lines.append("Namunaviy maskan · GPS mosligi tasdiqlanmagan.")
        lines.append(
            "\n24 soat · Sinov hisobi\n" + realgo.estimate_text(self.db, user, data.get("placeId"))
        )
        lines.append("Xarid bo‘lmasa, ulush yozilmaydi.")
        lines.append(
            "\nSharhingiz, surat va videolaringizni dastlabki 24 soatda xaridorlar ko‘radi. Keyin ular hammaga bepul ochiladi."
        )
        return "\n".join(lines)

    def locate(self, user, data, message):
        point = message.get("location") or message.get("venue", {}).get("location")
        if not point:
            return self.ask(user, data, "location", "Telegramdagi joylashuv tugmasini bosing.")
        result = realgo.locate(
            self.db, user, point["latitude"], point["longitude"], point.get("horizontal_accuracy")
        )
        places = list(result["nearby"])
        if data.get("selected"):
            selected = next(
                (p for p in realgo.places(self.db, user) if p["id"] == data["selected"]), None
            )
            if selected and selected["sample"]:
                places = [selected] + [p for p in places if p["id"] != selected["id"]]
            else:
                places.sort(key=lambda p: p["id"] != data["selected"])
        data.update(ticket=result["ticket"], area=result["area"], expires=int(time.time()) + LIFETIME)
        data["nearby"] = [self.place_info(p) for p in places]
        data["options"] = data["nearby"][:5]
        data.pop("typed", None)
        self.say(user, "Joylashuv olindi.", {"remove_keyboard": True})
        self.ask(user, data, "place")

    @staticmethod
    def place_info(place):
        return {key: place[key] for key in ("id", "name", "category", "sample")}

    def select_place(self, user, data, choice, text):
        if choice == "relocate":
            return self.ask(user, data, "location")
        if choice == "new" and data.get("typed"):
            data.update(placeId=None, name=data["typed"], sample=False)
            return self.ask(user, data, "category")
        if choice.isdigit() and int(choice) < len(data["options"]):
            place = data["options"][int(choice)]
            data.update(
                placeId=place["id"],
                name=place["name"],
                category=place["category"],
                sample=place["sample"],
            )
            return self.ask(user, data, "confirm" if data.get("editing") else "topic")
        if not 2 <= len(text) <= 80 or "\n" in text:
            raise ValueError("Maskan nomini 2–80 belgida yozing yoki takliflardan birini tanlang.")
        nearby = {p["id"] for p in data["nearby"]}
        options = [p for p in realgo.places(self.db, user, text) if p["sample"] or p["id"] in nearby]
        data["options"] = [self.place_info(p) for p in options[:5]]
        data["typed"] = text
        self.ask(user, data, "place")

    def attach(self, user, data, message):
        if message.get("photo"):
            kind = "photo"
            sizes = [p for p in message["photo"] if p.get("file_size", 0) <= MEDIA_LIMITS[kind]]
            if not sizes:
                raise ValueError("Surat uchun kichikroq fayl tanlang.")
            media = sizes[-1]
        elif message.get("video"):
            kind = "video"
            media = message["video"]
            if media.get("file_size", 0) > MEDIA_LIMITS[kind]:
                raise ValueError("12 MB gacha video yuboring.")
        else:
            raise ValueError("Telegramdagi surat yoki video yuborish tugmasidan foydalaning.")
        key = media.get("file_unique_id") or media["file_id"]
        if self.db.execute(
            "SELECT 1 FROM review_files WHERE user_id = ? AND file_key = ?", (user, key)
        ).fetchone():
            return
        counts = self.file_counts(user)
        if counts[kind] >= (4 if kind == "photo" else 1):
            raise ValueError("Bitta sharhga 4 tagacha surat va 1 ta video biriktiriladi.")
        try:
            contents = download_media(self.api, media["file_id"], kind)
        except ApiError as error:
            log.warning("Sharh faylini yuklashda xato · %s", error)
            raise ValueError(
                "Faylni yuklab bo‘lmadi. JPEG surat yoki MP4 videoni qayta yuboring."
            ) from None
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO review_files(user_id,file_key,kind,data) VALUES (?,?,?,?)",
                (user, key, kind, contents),
            )
        group = message.get("media_group_id")
        if group and data.get("group") == group:
            return
        data["group"] = group
        self.ask(user, data, "media")

    def submit(self, user, data):
        payload = {
            key: data[key]
            for key in (
                "ticket",
                "placeId",
                "name",
                "category",
                "topic",
                "score",
                "body",
                "people",
                "costs",
                "requestId",
            )
        }
        payload["media"] = [
            {"kind": kind, "data": contents}
            for kind, contents in self.db.execute(
                "SELECT kind,data FROM review_files WHERE user_id = ? ORDER BY id", (user,)
            )
        ]
        venue_id = realgo.save_review(self.db, user, payload)
        self.cancel(user)
        self.say(
            user,
            "✓  Sharhingiz e’lon qilindi.\n\n"
            + realgo.mine(self.db, user)[0]["rewardStatus"]
            + " (Toshkent vaqti).\nYangi xaridlardan tushgan ulushingizni sandiqda kuzating. "
            "Bu sinov balansi.",
            keys(
                [("Sandig‘im", "wallet")],
                [("Maskanni ko‘rish", f"place:{venue_id}")],
                [("Sharhlarim", "my_reviews"), ("Bosh sahifa", "home")],
            ),
        )

    def handle(self, user, action="", message=None):
        data = self.load(user)
        message = message or {}
        text = message.get("text", "").strip()
        if not data or not realgo.get_step(self.db, user).startswith("review:"):
            self.say(
                user,
                "Bu sharh shakli yopilgan. Yangi sharh yozish uchun /review ni bosing.",
                {"remove_keyboard": True},
            )
            return
        step = data["step"]
        tag = f"rv:{data['requestId'][:8]}:{step}:"
        if action and not action.startswith(tag):
            return self.ask(user, data, step)
        choice = action[len(tag) :]
        if choice == "cancel" or text == CANCEL:
            self.cancel(user)
            self.say(
                user,
                "Sharh bekor qilindi. Bosh sahifaga qaytish uchun /menu ni bosing.",
                {"remove_keyboard": True},
            )
            return
        try:
            self.advance(user, data, choice, text, message)
        except ValueError as error:
            self.ask(user, data, step, str(error))

    def advance(self, user, data, choice, text, message):
        step = data["step"]
        if step == "location":
            return self.locate(user, data, message)
        if step == "place":
            return self.select_place(user, data, choice, text)
        if step in ("category", "topic"):
            options = CATEGORIES if step == "category" else TOPICS
            if not choice.isdecimal() or int(choice) >= len(options):
                return self.ask(user, data, step)
            data[step] = options[int(choice)]
            next_step = "topic" if step == "category" else "score"
            return self.ask(user, data, "confirm" if data.get("editing") else next_step)
        if step == "score" and choice in ("1", "2", "3", "4", "5"):
            data["score"] = int(choice)
            return self.ask(user, data, "confirm" if data.get("editing") else "text")
        if step == "text":
            if not 8 <= len(text) <= 700:
                raise ValueError("Kamida 8 ta, ko‘pi bilan 700 ta belgi yozing.")
            data["body"] = text
            return self.ask(user, data, "confirm" if data.get("editing") else "people")
        if step == "people":
            value = choice or text
            if not re.fullmatch("[0-9]{1,2}", value) or not 1 <= int(value) <= 50:
                raise ValueError("Kishilar sonini 1 dan 50 gacha raqamda kiriting.")
            data["people"] = int(value)
            return self.ask(user, data, "costs")
        if step == "costs":
            data["costs"] = parse_costs("0" if choice == "skip" else text)
            return self.ask(user, data, "confirm" if data.get("editing") else "media")
        if step == "media":
            if choice == "done":
                return self.ask(user, data, "confirm")
            if choice == "clear":
                with self.db:
                    self.db.execute("DELETE FROM review_files WHERE user_id = ?", (user,))
                data.pop("group", None)
                return self.ask(user, data, "media")
            return self.attach(user, data, message)
        if step == "confirm":
            if choice == "submit":
                return self.submit(user, data)
            if choice in ("place", "text", "score", "people", "media"):
                data["editing"] = True
                return self.ask(user, data, choice)
        self.ask(user, data, step)
