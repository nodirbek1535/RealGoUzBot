# RealGo · O‘zbekiston

## Telegram’da ochish

1. VS Code’da `RealGoUzBot` papkasini oching. Eski dastur ishlab turgan bo‘lsa, yuqoridagi qizil **■ Stop** tugmasini bosing.
2. BotFather tokeni `.env` faylidagi `BOT_TOKEN=` qatorida turishi kerak. Avtomatik tunnel uchun `MINI_APP_URL=` ni bo‘sh qoldiring.
3. **Run and Debug → RealGo · Telegram + Mini App → F5** ni tanlang yoki shu papkada terminal orqali ishga tushiring.

   ```sh
   python3 bot.py --mini-app
   ```

4. Terminalda **Telegram ulandi** va **Mini App tayyor** xabarlari chiqqach, [@RealGoUzBot](https://t.me/RealGoUzBot) chatiga `/start` yuboring. **RealGo ilovasini ochish ↗** tugmasini bosing.

Kompyuter va internet namoyish davomida ishlab tursin. Vaqtinchalik HTTPS manzil qayta ishga tushganda o‘zgaradi. Yangi tugmani `/app` yoki `/start` bilan oling. VS Code’dagi F5 va terminal buyrug‘idan birini ishlating. Ikkala jarayon bir vaqtda ishga tushsa, port yoki Telegram 409 xatosi yuz berishi mumkin.

Desktop’dagi Mac nusxasiga `.tools/cloudflared` o‘rnatilgan. Boshqa kompyuterda manba ZIP’idan foydalansangiz, Python 3.9+ va [cloudflared](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) kerak. Uni PATH ichiga yoki loyiha papkasidagi `.tools/cloudflared` manziliga o‘rnating. Doimiy HTTPS serveringiz bo‘lsa, manzilini `MINI_APP_URL=` ga yozing. Bot shu manzilni ishlatadi.

Chat va mahalliy brauzer uchun `python3 bot.py` yetarli. [Mahalliy Mini App](http://127.0.0.1:8000) kompyuterda ochiladi. Telegram ichida Mini App foydalanuvchisi imzolangan Telegram ma’lumotlari bilan aniqlanadi. Mahalliy brauzerda sinov foydalanuvchisi alohida.

## Ikki daqiqalik namoyish

- **0–20 soniya**. “Sayohatga pul sarflashdan oldin joy hozir qandayligini qayerdan bilasiz?” Mini App’da Chorvoqni toping. Katalogda 10 joy va 100 namunaviy sharh bor.
- **20–50 soniya**. Ko‘lbo‘yi Villa sharhlarini 5 000 so‘mlik sinov tugmasi bilan oching. Xonaga berilgan yuqori bahoni basseyn haqidagi ikkita salbiy fikr bilan solishtiring. Savol berish bo‘limida “Puliga arziydimi?” deb yozing.
- **50–75 soniya**. Safar rejasida 4 kishi va 2 500 000 so‘m kiriting. Har bir kishi, guruh va xarajat turlari bo‘yicha hisobni ko‘rsating.
- **75–105 soniya**. Chatda /review yoki Mini App’da “Sharh yozish”ni tanlang. Telefon joylashuvini yuboring. Maskan nomini tasdiqlang yoki yangi nom kiriting. Baho, kuzatuv, suratlar, video va xarajatlarni ko‘rsating. Shaxsiy ma’lumotni e’lon qilmang.
- **105–120 soniya**. “Sandig‘im”ni oching. Boshqa foydalanuvchi to‘plamni sotib olganda sharh egasi ulush oladi. Oldindan ikki hisob bilan sinab qo‘yish mumkin.

## Sharh uchun ulush

“Sharh yozib ulush oling” tugmasi hisoblash misolini ochadi. 1, 5 yoki 10 xaridni tanlang. Maskan tanlanmaganda misol 5 muallif bilan hisoblanadi. Har biri bir xariddan 800 so‘m, 5 xariddan 4 000 so‘m, 10 xariddan 8 000 so‘m oladi. Maskan tanlansa, ilova oxirgi 24 soatdagi alohida mualliflarni siz bilan birga hisoblaydi. Bu taxmin boshqa mehmon xarid qilishi va mualliflar soni o‘zgarmasligiga asoslangan. O‘z xaridingizdan, sharhning o‘zidan yoki yuqori baho uchun pul berilmaydi.

“Sharhlarim”da har bir sharh uchun muddat tugash vaqti ko‘rinadi. Bir maskan uchun jami xaridlar va ulush shu joyning eng yangi sharhida ko‘rsatiladi. “Sandig‘im”da barcha tushumlar va yechish chegarasigacha qolgan summa bor.

## Ishlash tartibi

/start, /places, /review, /reviews, /wallet va /cancel buyruqlari ishlaydi. Telegram va Mini App bitta SQLite bazasidan foydalanadi. 4 tagacha JPEG (har biri 1,5 MB), 1 ta MP4 (12 MB) qo‘shish mumkin. Surat yoki videoda odamlar, manzil va boshqa shaxsiy ma’lumotlar bo‘lmasin. Video metama’lumotlari o‘chirilmaydi. Yuborishdan avval matnni tekshiring. Nashr qilingan sharh va fayllar bazada saqlanadi.

Har bir sharh e’lon qilingan paytdan 24 soat davomida pullik. Shundan keyin sharh va ilovalari “Bepul sharhlar” bo‘limida barcha RealGo foydalanuvchilariga ochiladi. Avvalgi ulushlar saqlanadi. Bepul o‘qishdan yangi ulush tushmaydi. Muallif o‘z sharhini har doim ko‘ra oladi. 10 ta maskan, vaqtlar, narxlar va 100 ta sharh namunaviy. Ularning vaqti 14:00 dagi ssenariyga nisbatan belgilangan. Suratlar tasviriy misol sifatida Wikimedia Commons’dan yuklangan. [Mualliflar va litsenziyalar](web/credits.html) shu faylda jamlangan. Namuna vaqti yangilanmaydi. Har bir namuna maskanida 8 ta yangi va 2 ta bepul sharh bor. Foydalanuvchilarning sharhlari haqiqiy vaqt bo‘yicha ochiladi.

Joylashuvdan taxminiy hudud topiladi. Foydalanuvchi nomni tasdiqlaydi. Yangi joy koordinatasi 3 kasr xonasigacha yaxlitlanadi. Mavjud foydalanuvchi maskani uchun 500 metr radius tekshiriladi. Namunalarga radius tatbiq etilmaydi. GPS va fayl formati tashrifning haqiqiyligini kafolatlamaydi. Hududlar [GeoNames](https://download.geonames.org/export/dump/) O‘zbekiston ma’lumotlaridan saralangan, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Safar rejasi har bir muallifning xarajat ko‘rsatilgan eng so‘nggi sharhini oladi. Guruh jami kishi soniga bo‘linadi va o‘rtacha qiymat yangi guruhga moslanadi. Haqiqiy xarajat bo‘lmasa, namunaviy maskanlarda namunalar ishlatiladi. Xarita taxminiy manzilgacha yo‘lni ochadi. Suhbat va tahlil lokal qoidalar orqali ishlaydi. Tashqi AI yoki bron xizmati ulanmagan.

Sinov xaridi 24 soat amal qiladi. 4 000 so‘m xaridordan boshqa haqiqiy mualliflar o‘rtasida teng taqsimlanadi. Platformaga 750 so‘m, fondga 250 so‘m va bo‘linmay qolgan ulush tushadi. Namuna mualliflari pul olmaydi. 50 000 so‘mdan boshlab yechish so‘rovi bazaga yoziladi. Haqiqiy to‘lov va kartaga o‘tkazma bajarilmaydi.

Loglar 'logs/realgo.log' fayliga yoziladi. Bir paytning o‘zida faqat bitta nusxani ishlating. Token, fayllar va foydalanuvchi bazasini tarqatmang. Namoyish davomida tunnel manzili o‘zgarsa /start ni qayta yuboring.

## Ikki hisob bilan ulushni sinash

Telegram hisobingizda joyga sharh qoldiring. “Sharhlarim” sahifasini ochiq qoldiring. Shu kompyuter brauzerida [mahalliy xaridor oynasini](http://127.0.0.1:8000/) oching va o‘sha joyni tanlang. Mahalliy oynada Telegram hisobidan alohida sinov xaridori ishlaydi. Manzilga to‘g‘ridan to‘g‘ri o‘tish uchun URL oxiriga `?place=1000` kabi joy raqamini yozish mumkin. Xaridni tasdiqlang. Sinov puli kartadan yechilmaydi.

Ulush xarid vaqtida hisoblanadi. Yagona faol muallifga 4 000 so‘m tushadi. Muallifning ochiq Mini App oynasi taxminan 4 soniyada yangilanadi. Telegram orqali muallifga xarid haqida shaxsiy bildirishnoma ham yuboriladi. Telegram xabar yetkazmasa ham, ulush sandiqda saqlanadi. “Sharhlarim”da joy bo‘yicha jami summa va oxirgi tushum ko‘rinadi. O‘zingiz ochgan to‘plam uchun sizga pul yozilmaydi. Amal qilayotgan 24 soatlik kirish bilan qayta o‘qish ham yangi xarid hisoblanmaydi.
