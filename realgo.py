"""Shared catalogue and transaction logic for Telegram and the Mini App."""

import base64
import hashlib
import json
import math
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from catalog import PLACES
from transport import MEDIA_LIMITS

TZ = timezone(timedelta(hours=5))
DAY, PRICE, THRESHOLD = 86400, 5000, 50000
AUTHOR_POOL = PRICE * 80 // 100
SERVICE_FEE = PRICE * 15 // 100
FIELDS = ("transport", "food", "entry", "stay", "other")
SAMPLES = {p["id"]: p for p in PLACES}
COVERS = "villa cabin kayak trail dinner bike plov coffee room pool".split()


def init_db(db):
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS rg_steps(uid INTEGER PRIMARY KEY,step TEXT);
    CREATE TABLE IF NOT EXISTS rg_places(id INTEGER PRIMARY KEY,name TEXT,category TEXT,area TEXT,lat REAL,lon REAL);
    CREATE TABLE IF NOT EXISTS rg_location(ticket TEXT PRIMARY KEY,uid INTEGER,lat REAL,lon REAL,area TEXT,expires INTEGER);
    CREATE TABLE IF NOT EXISTS rg_reviews(id INTEGER PRIMARY KEY,uid INTEGER,pid INTEGER,ts INTEGER,
        topic TEXT,score INTEGER,body TEXT,people INTEGER,costs TEXT,request TEXT,UNIQUE(uid,request));
    CREATE INDEX IF NOT EXISTS rg_latest ON rg_reviews(pid,ts);
    CREATE TABLE IF NOT EXISTS rg_media(id INTEGER PRIMARY KEY,rid INTEGER,kind TEXT,data BLOB);
    CREATE INDEX IF NOT EXISTS rg_files ON rg_media(rid);
    CREATE TABLE IF NOT EXISTS rg_pass(uid INTEGER,pid INTEGER,expires INTEGER,visible INTEGER,PRIMARY KEY(uid,pid));
    CREATE TABLE IF NOT EXISTS rg_sales(id INTEGER PRIMARY KEY,uid INTEGER,pid INTEGER,ts INTEGER,version TEXT,
        price INTEGER,platform INTEGER,fund INTEGER);
    CREATE TABLE IF NOT EXISTS rg_wallet(uid INTEGER,ts INTEGER,title TEXT,amount INTEGER,sale INTEGER,UNIQUE(uid,sale));
    CREATE TABLE IF NOT EXISTS rg_notices(uid INTEGER,sale INTEGER,tries INTEGER DEFAULT 0,
        due INTEGER DEFAULT 0, PRIMARY KEY(uid,sale));
    """)


def get_step(db, user):
    row = db.execute("SELECT step FROM rg_steps WHERE uid=?", (user,)).fetchone()
    return row[0] if row else ""


def set_step(db, user, step):
    with db:
        db.execute("INSERT OR REPLACE INTO rg_steps VALUES (?,?)", (user, step))


def money(n):
    return f"{n:,}".replace(",", " ") + " so‘m"


def fmt(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m · %H:%M")


def number(n, lo, hi):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError(f"{lo} dan {hi} gacha butun son kiriting.")
    return n


def string(s, lo, hi):
    if not isinstance(s, str) or not lo <= len(s.strip()) <= hi:
        raise ValueError(f"Matn {lo}–{hi} belgi bo‘lishi kerak.")
    return s.strip()


def norm(s):
    return re.sub(r"[^\w]", "", s.casefold())


def venue(db, pid):
    number(pid, 1, 2**53)
    p = SAMPLES.get(pid) or db.execute("SELECT * FROM rg_places WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ValueError("Manzil topilmadi.")
    return dict(p)


def distance(lat, lon, p):
    return 111200 * math.hypot(lat - p["lat"], (lon - p["lon"]) * math.cos(math.radians(lat)))


@lru_cache(maxsize=1)
def areas():
    data = Path(__file__).with_name("areas.tsv").read_text().splitlines()
    return [
        dict(lat=float(a), lon=float(b), name=n, region=r) for a, b, n, r in (s.split("\t") for s in data)
    ]


def locate(db, user, lat, lon, accuracy=None):
    if any(
        type(n) not in (int, float) or not -limit <= n <= limit for n, limit in [(lat, 90), (lon, 180)]
    ):
        raise ValueError("Joylashuvni qayta yuboring.")
    if accuracy is not None and (type(accuracy) not in (float, int) or not 0 <= accuracy <= 500):
        raise ValueError("GPS aniqligi past. Aniq joylashuvni yoqib qayta urinib ko‘ring.")
    nearest = min(areas(), key=lambda p: distance(lat, lon, p))
    area = nearest["name"] + " · " + nearest["region"]
    if distance(lat, lon, nearest) > 30000:
        area = "Hudud aniqlanmadi"
    if distance(lat, lon, dict(lat=41.311, lon=69.28)) < 9500:
        area = "Toshkent shahri"
    ticket = secrets.token_hex(18)
    now = int(time.time())
    with db:
        db.execute("DELETE FROM rg_location WHERE expires<=?", (now,))
        db.execute(
            "INSERT INTO rg_location VALUES (?,?,?,?,?,?)",
            (ticket, user, round(lat, 3), round(lon, 3), area, now + 2700),
        )
    near = sorted([(distance(lat, lon, p), p["id"]) for p in db.execute("SELECT * FROM rg_places")])
    return dict(ticket=ticket, area=area, nearby=[info(db, user, i) for d, i in near if d <= 500][:10])


def files(items):
    if not isinstance(items, list) or len(items) > 5:
        raise ValueError("4 ta rasm va 1 ta videogacha biriktiring.")
    left = dict(photo=4, video=1)
    for item in items:
        if not isinstance(item, dict) or item.get("kind") not in ("photo", "video"):
            raise ValueError("JPEG yoki MP4 faylini tanlang.")
        k, data = item["kind"], item.get("data")
        left[k] -= 1
        if isinstance(data, str):
            try:
                data = base64.b64decode(data.partition(",")[2], validate=True)
            except ValueError:
                raise ValueError("Faylni o‘qib bo‘lmadi.")
        if left[k] < 0 or not isinstance(data, bytes) or not 12 < len(data) <= MEDIA_LIMITS[k]:
            raise ValueError("4 ta JPEG (1,5 MB) va 1 ta MP4 (12 MB) gacha.")
        if not (data.startswith(b"\xff\xd8\xff") if k == "photo" else data[4:8] == b"ftyp"):
            raise ValueError("JPEG yoki MP4 faylini tanlang.")
        yield k, data


def save_review(db, user, d):
    req = string(d.get("requestId"), 8, 80)
    name, category = string(d.get("name"), 2, 80), string(d.get("category"), 2, 45)
    topic, body = string(d.get("topic"), 2, 45), string(d.get("body"), 8, 700)
    score, people = number(d.get("score"), 1, 5), number(d.get("people"), 1, 50)
    if not isinstance(d.get("costs"), dict):
        raise ValueError("Xarajatlarni tekshiring.")
    costs = {k: number(d["costs"].get(k, 0), 0, 100000000) for k in FIELDS}
    media = list(files(d.get("media", [])))
    now = int(time.time())
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT pid FROM rg_reviews WHERE uid=? AND request=?", (user, req)).fetchone()
        if old:
            return old[0]
        ticket = string(d.get("ticket"), 1, 80)
        point = db.execute(
            "SELECT * FROM rg_location WHERE ticket=? AND uid=? AND expires>?", (ticket, user, now)
        ).fetchone()
        if not point:
            raise ValueError("Joylashuvni qayta yuboring. Tasdiq 45 daqiqa amal qiladi.")
        pid = d.get("placeId")
        if pid is None:
            for p in db.execute("SELECT * FROM rg_places"):
                if norm(p["name"]) == norm(name) and distance(point["lat"], point["lon"], p) <= 500:
                    pid = p["id"]
                    break
            else:
                pid = db.execute("SELECT COALESCE(MAX(id),999)+1 FROM rg_places").fetchone()[0]
                db.execute(
                    "INSERT INTO rg_places VALUES (?,?,?,?,?,?)",
                    (pid, name, category, point["area"], point["lat"], point["lon"]),
                )
        p = venue(db, pid)
        if pid not in SAMPLES and distance(point["lat"], point["lon"], p) > 500:
            raise ValueError("Maskan 500 metrdan uzoqda. Yaqinroq joyni tanlang.")
        rid = db.execute(
            "INSERT INTO rg_reviews VALUES(NULL,?,?,?,?,?,?,?,?,?)",
            (user, pid, now, topic, score, body, people, json.dumps(costs), req),
        ).lastrowid
        db.executemany("INSERT INTO rg_media VALUES(NULL,?,?,?)", [(rid, k, b) for k, b in media])
        db.execute("DELETE FROM rg_location WHERE ticket=?", (ticket,))
        return pid


def access(db, user, pid):
    return bool(
        db.execute(
            "SELECT 1 FROM rg_pass WHERE uid=? AND pid=? AND visible AND expires>?",
            (user, pid, time.time()),
        ).fetchone()
    )


def media_file(db, user, fid):
    r = db.execute(
        """SELECT m.kind,m.data,r.pid,r.uid,r.ts FROM rg_media m JOIN rg_reviews r
                      ON r.id=m.rid WHERE m.id=?""",
        (fid,),
    ).fetchone()
    if r and (user == r["uid"] or r["ts"] <= time.time() - DAY or access(db, user, r["pid"])):
        return r["kind"], r["data"]
    raise ValueError("Bu fayl dastlabki 24 soatda faqat xaridor va muallifga ochiq.")


def review(db, r):
    costs = json.loads(r["costs"])
    return dict(
        id=r["id"],
        placeId=r["pid"],
        placeName=venue(db, r["pid"])["name"],
        topic=r["topic"],
        author="Mehmon",
        score=r["score"],
        date=fmt(r["ts"]),
        freeAt=r["ts"] + DAY,
        body=r["body"],
        sample=False,
        perPerson=round(sum(costs.values()) / r["people"]) or None,
        people=r["people"],
        media=[
            dict(kind=k, url=f"/api/media/{i}")
            for i, k in db.execute("SELECT id,kind FROM rg_media WHERE rid=?", (r["id"],))
        ],
    )


def mine(db, user):
    # One award per author and purchase, even with several reviews of one place.
    totals = {
        pid: (n, amount)
        for pid, n, amount in db.execute(
            """SELECT s.pid, count(*), sum(w.amount) FROM rg_wallet w
           JOIN rg_sales s ON w.sale=s.id WHERE w.uid=? GROUP BY s.pid""",
            (user,),
        )
    }
    items = []
    seen = set()
    for r in db.execute("SELECT * FROM rg_reviews WHERE uid=? ORDER BY id DESC", (user,)):
        pid = r["pid"]
        item = review(db, r)
        expiry = r["ts"] + DAY
        item["rewardStatus"] = (
            "Hammaga bepul ochilish vaqti · " + fmt(expiry)
            if expiry > time.time()
            else "Ulush muddati tugadi · Hammaga bepul"
        )
        if pid not in seen:
            count, earned = totals.get(pid, (0, 0))
            item["venueIncome"] = f"Bu joydan jami · {count} xarid · {money(earned)}"
            if count:
                ts, amount = db.execute(
                    """SELECT w.ts,w.amount FROM rg_wallet w JOIN rg_sales s ON w.sale=s.id
                    WHERE w.uid=? AND s.pid=? ORDER BY w.rowid DESC LIMIT 1""",
                    (user, pid),
                ).fetchone()
                item["incomeNote"] = f"Oxirgi tushum · +{money(amount)} · {fmt(ts)}"
            elif expiry > time.time():
                item["incomeNote"] = ("O‘zingiz ochgansiz. " if access(db, user, pid) else "") + (
                    "Boshqa odam to‘plamni xarid qilsa, ulush tushadi. Qayta ochish hisoblanmaydi."
                )
            seen.add(pid)
        items.append(item)
    return items


def share_for(count):
    return AUTHOR_POOL // count if count else 0


def offer(db, user, pid=None):
    """Estimate a purchase by a non-author after this user posts."""
    others = 0
    if pid is not None:
        others = db.execute(
            "SELECT count(DISTINCT uid) FROM rg_reviews WHERE pid=? AND ts>? AND uid<>?",
            (pid, time.time() - DAY, user),
        ).fetchone()[0]
    return dict(authors=others + 1, share=share_for(others + 1))


def reward_rules():
    return [
        f"Har bir {money(PRICE)}lik xaridning 80 foizi ({money(AUTHOR_POOL)}) mualliflarga teng bo‘linadi. 15 foizi xizmatga, 5 foizi fondga tushadi.",
        "Sharhingiz e’lon qilingandan keyin 24 soat ichida boshqa odam shu joy sharhlarini sotib olsa, ulushingiz darhol sandiqqa tushadi. 24 soatdan keyin sharh, surat va video hammaga bepul ochiladi. Bepul o‘qishdan ulush tushmaydi.",
        "Bir joyda bitta muallifga bitta ulush beriladi. O‘z xaridingiz, qayta ochish va namunaviy sharhlar hisobga olinmaydi. Baho, surat va video ulushni o‘zgartirmaydi.",
        f"{money(THRESHOLD)} yig‘ilgach, yechish so‘rovini berishingiz mumkin. Bu sinov balansi, kartaga pul o‘tkazilmaydi.",
    ]


def estimate_text(db, user, pid):
    quote = offer(db, user, pid)
    count, share = quote["authors"], quote["share"]
    return (
        f"Siz bilan {count} ta muallif bo‘lsa, har yangi xariddan sizga {money(share)}. "
        f"5 ta xaridda {money(share * 5)}. Bu taxmin, ulush xarid paytida hisoblanadi."
    )


def recent(db, pid, now=None):
    return db.execute(
        "SELECT * FROM rg_reviews WHERE pid=? AND ts>? ORDER BY id DESC",
        (pid, (time.time() if now is None else now) - DAY),
    ).fetchall()


def timeline(db, p, now=None, public=False):
    pid = p["id"]
    cutoff = (time.time() if now is None else now) - DAY
    op = "<=" if public else ">"
    rows = [
        review(db, r)
        for r in db.execute(
            f"SELECT * FROM rg_reviews WHERE pid=? AND ts{op}? ORDER BY ts DESC,id DESC", (pid, cutoff)
        )
    ]
    for i, r in enumerate(sorted(p.get("reviews", []), key=lambda x: x["age"])):
        if (r["age"] >= 1440) != public:
            continue
        mins = 840 - r["age"]
        date = ("Kecha " if mins < 0 else "") + f"{mins // 60 % 24:02}:{mins % 60:02}"
        photo = r["photo"] if pid == 1 else COVERS[pid - 1] if i == 0 else ""
        rows.append(
            dict(
                id=-100 * pid - i,
                placeId=pid,
                placeName=p["name"],
                topic=r["topic"],
                author=r["name"],
                score=r["score"],
                date=date,
                body=r["body"],
                sample=True,
                people=1,
                perPerson=sum(r["costs"].values()),
                media=[dict(kind="photo", url="/" + photo + ".jpg")] if photo else [],
            )
        )
    return rows


def plan(db, pid, people, budget=0):
    number(people, 1, 50)
    number(budget, 0, 100000000000)
    p = venue(db, pid)
    by_user = {}
    for r in recent(db, pid):
        c = json.loads(r["costs"])
        if sum(c.values()):
            by_user.setdefault(r["uid"], {k: v / r["people"] for k, v in c.items()})
    values = list(by_user.values()) or [r["costs"] for r in p.get("reviews", [])]
    costs = {k: round(people * sum(c[k] for c in values) / len(values)) for k in FIELDS} if values else {}
    total = sum(costs.values()) if values else None
    estimates = [round(sum(c.values()) * people) for c in values]
    advice = "Yo‘l xarajati qayerdan chiqishingizga qarab farq qiladi."
    if total and budget:
        advice = (
            money(budget - total) + " ortadi."
            if budget >= total
            else money(total - budget) + " yetishmaydi."
        )
    if not total:
        advice = "Hali hech kim xarajat kiritmagan."
    steps = p.get("tips") or [
        p["area"] + " hududidagi manzilni xaritada tekshiring.",
        p["name"] + " uchun ish vaqti va narxni oldindan aniqlang.",
        "Qaytish uchun transport rejasini tuzing.",
    ]
    url = f"https://www.google.com/maps/dir/?api=1&destination={p['lat']},{p['lon']}"
    return dict(
        people=people,
        total=total,
        average=round(total / people) if total else None,
        min=min(estimates, default=None),
        max=max(estimates, default=None),
        count=len(values),
        sample=bool(values and not by_user),
        costs=costs,
        steps=steps,
        advice=advice,
        mapUrl=url,
    )


def info(db, user, pid, rows=None, now=None):
    now = time.time() if now is None else now
    p = venue(db, pid)
    rows = timeline(db, p, now) if rows is None else rows
    free = db.execute(
        "SELECT count(*),max(ts) FROM rg_reviews WHERE pid=? AND ts<=?", (pid, now - DAY)
    ).fetchone()
    free_count = free[0] + sum(r["age"] >= 1440 for r in p.get("reviews", []))
    transitions = [r["freeAt"] - now for r in rows if not r["sample"]]
    estimate = plan(db, pid, 1)
    kinds = [m["kind"] for r in rows for m in r["media"]]
    version = hashlib.sha256(str([pid] + [r["id"] for r in rows]).encode()).hexdigest()[:12]
    return dict(
        id=pid,
        name=p["name"],
        area=p["area"],
        category=p["category"],
        sample=pid in SAMPLES,
        image="/" + COVERS[pid - 1] + ".jpg" if pid in SAMPLES else None,
        description=p.get("description", "Mehmonlar qo‘shgan manzil. Xaritadagi nuqta taxminiy."),
        count=len(rows) + free_count,
        freshCount=len(rows),
        freeCount=free_count,
        nextFreeIn=min(transitions, default=None),
        photos=kinds.count("photo"),
        videos=kinds.count("video"),
        rating=round(sum(r["score"] for r in rows) / len(rows), 1) if rows else None,
        latest=rows[0]["date"] if rows else (fmt(free[1]) if free[1] else ""),
        average=estimate["average"],
        mapUrl=estimate["mapUrl"],
        opened=access(db, user, pid),
        price=PRICE if rows else 0,
        reward=offer(db, user, pid),
        hasOwnReview=bool(
            db.execute(
                "SELECT 1 FROM rg_reviews WHERE uid=? AND pid=? AND ts>? LIMIT 1",
                (user, pid, time.time() - DAY),
            ).fetchone()
        ),
        version=version,
    )


def places(db, user, search=""):
    result = []
    for pid in list(SAMPLES) + [r[0] for r in db.execute("SELECT id FROM rg_places ORDER BY id DESC")]:
        p = venue(db, pid)
        if norm(search) in norm(" ".join(p[k] for k in ("name", "area", "category"))):
            result.append(info(db, user, pid))
    return result


def unlock(db, user, pid, version):
    with db:
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        p = info(db, user, pid, now=now)
        if not p["freshCount"]:
            raise ValueError("Hamma sharhlar bepul. Maskanni qayta oching.")
        if p["version"] != version:
            raise ValueError("Sharhlar o‘zgardi. Manzilni qayta oching.")
        if db.execute(
            "SELECT 1 FROM rg_pass WHERE uid=? AND pid=? AND expires>?", (user, pid, now)
        ).fetchone():
            db.execute("UPDATE rg_pass SET visible=1 WHERE uid=? AND pid=?", (user, pid))
            return
        authors = sorted({r["uid"] for r in recent(db, pid, now)} - {user})
        # Sample personas have no account. Never credit the buyer.
        share = share_for(len(authors))
        fund = PRICE - SERVICE_FEE - share * len(authors)
        sale = db.execute(
            "INSERT INTO rg_sales VALUES(NULL,?,?,?,?,?,?,?)",
            (user, pid, now, version, PRICE, SERVICE_FEE, fund),
        ).lastrowid
        db.executemany(
            "INSERT INTO rg_wallet VALUES(?,?,?,?,?)",
            [(author, now, p["name"], share, sale) for author in authors],
        )
        if share:
            db.executemany(
                "INSERT INTO rg_notices(uid,sale) VALUES(?,?)",
                [(author, sale) for author in authors if author > 0],
            )
        db.execute("INSERT OR REPLACE INTO rg_pass VALUES(?,?,?,1)", (user, pid, now + DAY))


def reset(db, user, pid):
    if pid in SAMPLES:
        with db:
            db.execute("UPDATE rg_pass SET visible=0 WHERE uid=? AND pid=?", (user, pid))


def wallet_version(db, user):
    return db.execute("SELECT COALESCE(MAX(rowid),0) FROM rg_wallet WHERE uid=?", (user,)).fetchone()[0]


def earnings(db, user, after):
    with db:
        db.execute("BEGIN")
        revision = wallet_version(db, user)
        if revision == after:
            return dict(revision=revision)
        return dict(revision=revision, wallet=wallet(db, user), reviews=mine(db, user))


def wallet(db, user):
    history = [
        dict(id=i, title=t, amount=a, date=fmt(ts))
        for i, t, a, ts in db.execute(
            "SELECT rowid,title,amount,ts FROM rg_wallet WHERE uid=? ORDER BY rowid DESC", (user,)
        )
    ]
    return dict(
        history=history,
        revision=history[0]["id"] if history else 0,
        balance=sum(h["amount"] for h in history),
        sold=sum(h["amount"] > 0 for h in history),
        threshold=THRESHOLD,
        pending=-sum(min(0, h["amount"]) for h in history),
    )


def withdraw(db, user):
    with db:
        db.execute("BEGIN IMMEDIATE")
        balance = wallet(db, user)["balance"]
        if balance < THRESHOLD:
            raise ValueError("Eng kam summa " + money(THRESHOLD) + ".")
        db.execute(
            "INSERT INTO rg_wallet VALUES(?,?,?,?,NULL)",
            (user, int(time.time()), "Yechish so‘rovi", -balance),
        )
    return dict(wallet=wallet(db, user), message="Sinov so‘rovi saqlandi. Haqiqiy pul o‘tkazilmadi.")


def detail(db, user, pid):
    now = time.time()
    place = venue(db, pid)
    rows = timeline(db, place, now)
    public = timeline(db, place, now, public=True)
    p = info(db, user, pid, rows, now)
    report = None
    if p["opened"] and rows:
        good = [r for r in rows if r["score"] >= 4]
        weak = [r for r in rows if r["score"] <= 3]
        summary = f"{len(rows)} ta sharhdan {len(good)} tasida kamida 4 ball berilgan."
        if good:
            summary += "\nYaxshi baho · " + good[0]["body"][:200]
        if weak:
            summary += "\nE’tibor bering · " + weak[0]["body"][:200]
        report = dict(
            summary=summary,
            reviews=rows,
            questions=["Puliga arziydimi?", "Nimaga e’tibor beray?", rows[0]["topic"] + " haqida"],
            split="Sinov hisobi · 80% xaridordan boshqa mualliflarga, 15% xizmatga, 5% fondga. Muallif bo‘lmasa, uning ulushi fondga o‘tadi.",
        )
    return dict(place=p, report=report, publicReviews=public)


def chat(db, user, pid, question):
    q = norm(string(question, 1, 500))
    data = detail(db, user, pid)
    report, p = data["report"], data["place"]
    if not report:
        raise ValueError("Avval sharhlarni oching.")
    if any(k in q for k in ["pul", "arzi", "narx", "xarajat", "sum", "som", "qancha"]):
        avg = p["average"]
        return (
            ("Bir kishiga taxminan " + money(avg) + ". ") if avg else "Xarajat hali noma’lum. "
        ) + report["summary"]
    if any(k in q for k in ["etibor", "muammo", "kamchilik", "yomon"]):
        return (
            "\n".join(r["body"] for r in report["reviews"] if r["score"] <= 3)[:1200]
            or "Past baholar yo‘q."
        )
    matching = [
        r["date"] + " · " + r["body"]
        for r in report["reviews"]
        if norm(r["topic"]) in q
        or any(norm(w) in norm(r["body"]) for w in question.split() if len(norm(w)) >= 4)
    ]
    return "\n".join(matching[:3]) or "Bu savolga aniq ma’lumot topilmadi.\n" + report["summary"]


def session(db, user):
    snapshot = wallet(db, user)
    return dict(
        ready=True,
        places=places(db, user),
        reviews=mine(db, user),
        wallet=snapshot,
        rewards=dict(pool=AUTHOR_POOL, price=PRICE, rules=reward_rules()),
        selected=None,
    )
