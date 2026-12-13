"""RealGo pilot fixtures. All venues, visits, prices and opinions are fictional.

Coordinates represent broad areas for the map preview. They must never be used
to verify a visitor's location or as an entrance address for navigation.
The pilot clock is fixed at 14:00 in Tashkent.
"""
from random import Random


_NAMES = (
    "Aziza", "Bekzod", "Madina", "Ozoda", "Javohir", "Dilfuza", "Rustam",
    "Nilufar", "Kamol", "Jamila", "Abror", "Sevara", "Farhod", "Sarvinoz",
    "Alisher", "Umida", "Diyor", "Nodira", "Asilbek", "Feruza", "Gulnoza",
    "Sardor", "Mohira", "Islom", "Malika", "Akmal", "Bahodir", "Lola",
    "Adham", "Maftuna", "Oybek", "Shahlo", "Ulug‘bek", "Sabina", "Anvar",
    "Shahzoda", "Nargiza", "Jahongir", "Shaxnoza", "Kamron", "Ziyoda",
    "Samandar", "Ra’no", "Otabek", "Zafar", "Yulduz", "Zarina", "Ali",
    "Shodiyor", "Iroda", "Jasur", "Munisa", "Aziz", "Zilola", "Dildora",
)
_COST_KEYS = ("transport", "food", "entry", "stay", "other")


def _place(number, name, area, category, center, image, description, tips, spend, observations):
    """Use stable visitor profiles, keeping posted ticket and room rates fixed.

    The spend tuple is in thousands of so‘m for one visitor's outing. Transport,
    meals and extras vary with the visitor. An observation's optional fourth
    item selects an illustration, and its fifth overrides the visit's costs.
    """
    rng = Random(7000 + number)
    names = rng.sample(_NAMES, len(observations))
    ages = sorted(rng.sample(range(5, 1400), len(observations)), reverse=True)
    if number == 1:
        names = list(_NAMES[:10])
        ages = [290, 138, 55, 1350, 1195, 1050, 989, 442, 360, 197]

    # Two free examples from the previous morning in the fixed 14:00 scenario.
    oldest = sorted(range(len(ages)), key=ages.__getitem__, reverse=True)[:2]
    for idx, age in zip(oldest, (1650, 1530)):
        ages[idx] = age
    reviews = []
    for author, age, row in zip(names, ages, observations):
        topic, score, body = row[:3]
        rates = row[4] if len(row) > 4 else spend
        costs = {}
        for key, rate in zip(_COST_KEYS, rates):
            if key in ("transport", "food", "other") and len(row) <= 4:
                rate = round(rate * rng.choice([0.70, 0.85, 1.00, 1.10, 1.25, 1.35]))
            costs[key] = rate * 1000
        reviews.append({
            "name": author, "topic": topic, "score": score, "body": body,
            "age": age, "costs": costs, "photo": row[3] if len(row) > 3 else "",
        })
    return {
        "id": number, "name": name, "area": area, "category": category,
        "lat": center[0], "lon": center[1], "image": image, "description": description,
        "tips": tips, "reviews": reviews,
    }


PLACES = [
    _place(
        1, "Ko‘lbo‘yi Villa", "Chorvoq", "Dala hovli", (41.63, 70.01), "villa",
        "Ko‘l tomondagi ayvonli dala hovli. Ikki kishilik xona bir kechaga 850 000 so‘m.",
        ["Yo‘lga chiqishdan avval basseyn holatini so‘rang.",
         "Kirishda xonangizning ayvoni qaysi tomonga qaraganini tekshiring.",
         "Kechki sayrdan so‘ng qaytish taksisini oldindan kelishing."],
        (90, 105, 0, 425, 20),
        [
            ("Xona", 5, "Ikki kishilik xona yig‘ishtirilgan, choyshablar toza edi.", "room"),
            ("Basseyn", 2, "Basseyn yonidagi eshik yopiq edi. Ochilish vaqti ko‘rsatilmagan.", "pool"),
            ("Basseyn", 2, "Borganimizda basseyn hali yopiq edi. Qachon ochilishi noma’lum."),
            ("Narx", 4, "Ikki kishilik xonaga 850 ming to‘ladik. Ertalabki ovqatni alohida oldik."),
            ("Hudud", 5, "Ayvondan ko‘l ko‘rinadi. Kechki salqinda shu yerning o‘zida choy ichdik.", "villa"),
            ("Oshxona", 3, "Oshxonada idish-tovoq yetarli, lekin ikkala pichoq ham o‘tmas ekan."),
            ("Avtoturargoh", 4, "Ikki mashinamiz hovliga sig‘di. Uchinchi mashinani ko‘chada qoldirishga to‘g‘ri keldi."),
            ("Xizmat", 5, "Bola uchun so‘ragan qo‘shimcha ko‘rpamizni besh daqiqada olib kelishdi."),
            ("Internet", 3, "Pastki qavatda videoqo‘ng‘iroq uzilmadi, ayvonda esa ovoz qotib qoldi."),
            ("Nonushta", 4, "Tuxum, qaymoq va issiq non berishdi. Bolaga alohida bo‘tqa ham pishirib berishdi."),
        ],
    ),
    _place(
        2, "Tog‘soy Villa", "Chimgan", "Dala hovli", (41.55, 70.02), "villa",
        "Tog‘ yonbag‘ridagi kichik hovli. Ikki kishilik xona bir kechaga 790 000 so‘m.",
        ["Balandlikka chiqishdan oldin uy egasidan burilish belgisini so‘rang.",
         "Yuklarni tushirgach, soy bo‘yidagi piyoda yo‘lni aylaning.",
         "Kechki ovqatga mangal kerak bo‘lsa, kelganda aytib qo‘ying."],
        (105, 92, 0, 395, 15),
        [
            ("Yo‘l", 3, "Katta yo‘ldan keyingi oxirgi burilish tor. Qarshidan mashina kelsa, kutib turishga to‘g‘ri keladi."),
            ("Xona", 5, "Burchakdagi xonani oldik. Derazalarni ochsangiz soy shovqini eshitiladi.", "room"),
            ("Isitish", 4, "Tunda salqin tushdi, devordagi isitgich bilan xonani tezda ilitdik."),
            ("Ovqat", 3, "Mangal bepul chiqdi. Ko‘mirni olish uchun yana do‘konga tushdim."),
            ("Bolalar", 4, "Bolalar maydonchasini oshxona derazasidan kuzatib tursa bo‘lar ekan."),
            ("Narx", 5, "Ikkimiz xonaning 790 ming so‘mini teng bo‘ldik. Ertalabki choy ham ichida."),
            ("Qulaylik", 2, "Ikkinchi qavatga ko‘tariladigan zinapoya tik. Onamga pastki qavatni so‘radim."),
            ("Hudud", 5, "Orqa tarafdagi so‘rida besh kishi bemalol o‘tirdik. Daraxt soyasi tushib turadi.", "villa"),
            ("Aloqa", 3, "Mobil internet hovlida durust. Xonaga kirgach mehmonlar uchun Wi-Fi ga ulandik."),
            ("Xizmat", 4, "Chiqish vaqtida taksi kechikdi, chamadonlarni yana bir soat saqlab berishdi."),
        ],
    ),
    _place(
        3, "Shabada eshkak klubi", "Chorvoq", "Suv sporti", (41.64, 70.02), "nature",
        "Sohildan qisqa sayr uchun bir va ikki kishilik qayiqlar ijarasi.",
        ["Sohilga tushishdan avval ijara ochiqligini aniqlang.",
         "Qutqaruv nimchasini kiyib, yo‘riqchi bilan tanishing.",
         "Sayrdan keyin buyumlaringizni saqlash joyidan oling."],
        (72, 42, 85, 0, 12),
        [
            ("Ijara", 4, "Yarim soatlik ijara vaqtini qayiqni suvga tushirgach hisoblashdi."),
            ("Navbat", 2, "Ikki kishilik qayiq bo‘shashini 35 daqiqa kutdik. Yakkaliklari bo‘sh edi."),
            ("Xizmat", 5, "Birinchi marta eshkak eshdim. Yo‘riqchi qirg‘oqda mashq qildirib keyin kuzatib bordi."),
            ("Jihoz", 4, "Suv o‘tkazmaydigan kichik xaltaga telefon bilan kalitim sig‘di."),
            ("Sohil", 4, "Qayiq turadigan joygacha toshloq yo‘ldan tushiladi. Poyabzalimni pastda yechdim.", "nature"),
            ("Kiyim almashtirish", 3, "Kabina ichida o‘rindiq bor. Nam kiyim osadigan ilgak yetishmadi."),
            ("Ob-havo", 3, "Shamol kuchayganda ijarani vaqtincha to‘xtatishdi. Navbatimizni saqlab qolishdi."),
            ("Narx", 5, "85 mingga qayiq ham, nimcha ham kirdi. Faqat ichimlikka qo‘shimcha sarfladim."),
            ("Bolalar", 3, "Kichik o‘lchamdagi nimcha bitta ekan. Ikki farzandimiz navbat bilan chiqdi."),
            ("To‘lov", 4, "Sohildagi kassada kartam o‘tdi. Qog‘oz chiptaga qaytish vaqtini yozib berishdi."),
        ],
    ),
    _place(
        4, "Archa izi", "Chimgan", "Piyoda sayr", (41.56, 70.03), "nature",
        "Archazor bo‘ylab kuzatuv maydonchasiga olib boradigan qisqa sayr yo‘li.",
        ["Yo‘l boshidagi xaritani suratga oling.", "Birinchi maydonchada suv va dam olishga vaqt ajrating.",
         "Qaytishda soy bo‘yidagi belgilangan yo‘lakdan foydalaning."],
        (85, 45, 25, 0, 8),
        [
            ("Davomiylik", 5, "Suratga tushish uchun to‘xtab, yuqori maydonchaga 47 daqiqada chiqdik."),
            ("Belgilar", 3, "Ikkinchi ayrilishda strelkani shoxlar berkitib qolgan. Guruhimiz oldinga o‘tib ketibdi."),
            ("Tabiat", 5, "Archazor tugashi bilan butun vodiy ochiladi. Eng chiroyli kadrim shu yerda chiqdi.", "nature"),
            ("Suv", 3, "Yo‘l boshidagi do‘konda suv oldim. Tepada savdo nuqtasini uchratmadim."),
            ("Bolalar", 4, "Olti yoshli qizim bilan pastki halqani aylanib qaytdik. Ikki joyda skameyka bor ekan."),
            ("Gid", 5, "Gid o‘simliklarni tanishtirib bordi. Kattalarni ham, bolalarni ham suhbatga tortdi."),
            ("Yo‘lak", 2, "Yomg‘irdan keyin pastki qismida loy ancha ko‘p edi. Oyoq kiyimim rosa kir bo‘ldi."),
            ("Aloqa", 3, "Tepadagi suratlarni pastga qaytgach jo‘natdim. Yo‘lda tarmoq onda-sonda chiqdi."),
            ("Kirish", 4, "Chipta kassasidagi sxemada uch xil masofa bor. Eng qisqasini tanladim."),
            ("Dam olish", 4, "Oxirgi bekatda yog‘och stol bor, ammo soyaga tushadigan joylar band edi."),
        ],
    ),
    _place(
        5, "Tokzor supasi", "Parkent", "Restoran", (41.29, 69.68), "food",
        "Uzumzor ichidagi oilaviy oshxona. Supa hamda yopiq zalda xizmat ko‘rsatiladi.",
        ["Supa kerak bo‘lsa, kelish vaqtini ayting.", "Taom buyurganda porsiya hajmini so‘rang.",
         "Choydan so‘ng tokzor chetidagi sayr yo‘liga chiqing."],
        (52, 110, 0, 0, 10),
        [
            ("Taom", 5, "Qozon kabobning go‘shti yumshoq, kartoshkasi qizarib chiqqan. Bitta lagan ikkimizga yetdi.", "food"),
            ("Xizmat", 3, "Choyni darrov keltirishdi, issiq ovqatga qariyb qirq daqiqa ketdi."),
            ("Supa", 4, "Shamol esganda tok soyasidagi supa salqin ekan. Yostiqlarni so‘ragach qo‘shib berishdi."),
            ("Narx", 3, "Chekda xizmat haqi alohida chiqdi. Menyuning oxirgi betida yozilgan ekan."),
            ("Bolalar", 5, "O‘g‘lim uchun ziravorsiz sho‘rva so‘radik. Kichik kosada alohida olib kelishdi."),
            ("Yo‘l", 4, "Kirish qishloq yo‘lining chap tomonida. Darvozadan keyin mashina aylantirish oson."),
            ("Shovqin", 2, "Yopiq zalda tug‘ilgan kun bo‘layotgan ekan. Musiqa balandligidan tashqariga chiqdik."),
            ("Menyu", 4, "Go‘shtsiz variantga ko‘katli somsa va achchiq-chuchuk oldim. Xamiri yupqa."),
            ("Tozalik", 4, "Hovlidagi qo‘l yuvish joyida sovun ham, qog‘oz sochiq ham bor edi."),
            ("Hisob", 5, "Olti kishilik hisobni bo‘lib to‘ladik. Har birimizga nima olganimizni aytib chiqishdi."),
        ],
    ),
    _place(
        6, "G‘ildirakli sayr", "G‘azalkent", "Velosiped ijarasi", (41.56, 69.77), "service",
        "Shahar chetidagi aylana yo‘lak uchun velosiped va bolalar o‘rindig‘i ijarasi.",
        ["Bo‘yingizga mos velosipedni tanlang.", "Yo‘lak sxemasidan qaytish nuqtasini belgilang.",
         "Qaytganda jihozlarni topshirish uchun o‘n daqiqa qoldiring."],
        (38, 30, 0, 0, 55),
        [
            ("Ijara", 4, "Bir soat ichida qisqa yo‘lni ikki marta aylandim. Daqiqalarni kartochkaga yozishadi."),
            ("Jihoz", 5, "Egarning balandligini joyida moslab berishdi. Shlem o‘lchamini ham tanlash mumkin."),
            ("Bolalar", 2, "Bolalar o‘rindig‘i band chiqdi. Yarmarka yonidagi skameykada yigirma daqiqa kutdik."),
            ("Yo‘l", 4, "Kanal bo‘yidagi tekis yo‘lak menga yoqdi. So‘nggi qismida biroz shag‘al bor.", "nature"),
            ("To‘lov", 3, "Kartadan to‘ladim, lekin garovga naqd pul so‘rashdi. Qaytishda to‘liq qaytarishdi."),
            ("Ustaxona", 5, "Zanjir shovqin qilganini aytdim. Usta besh daqiqada to‘g‘rilab berdi."),
            ("Qulaylik", 3, "Ryukzakni topshiradigan javon bor ekan. Katta chamadonimiz sig‘madi."),
            ("Tanlov", 4, "Ikkita past ramali velosiped qolgandi. Opam ikkovimiz bemalol mindik."),
            ("Xarita", 5, "Qaytib kelish uchun telefonimga yo‘l chizmasini jo‘natishdi. Qog‘oz nusxasi ham bor."),
            ("Ichimlik", 3, "Ijara joyida suv tugagan ekan. Faqat bekatdagi kichik do‘kondan topdim."),
        ],
    ),
    _place(
        7, "Tandir va rayhon", "Toshkent", "Milliy taomlar", (41.30, 69.27), "food",
        "Tandir somsa, sho‘rva va mavsumiy salatlar beriladigan kichik oshxona.",
        ["Yangi somsa qachon chiqishini kassadan biling.", "Kosa hajmini tanlab sho‘rva oling.",
         "Olib ketadigan taomlarni chiqish yonidagi oynadan oling."],
        (12, 64, 0, 0, 5),
        [
            ("Somsa", 5, "Tandirdan chiqqan birinchi patnisga ulgurdim. Somsaning cheti qarsildoq, ichi sersuv edi.", "food"),
            ("Navbat", 3, "Tushlik paytida kassaga navbat ko‘chagacha cho‘zildi. To‘lovga 17 daqiqa ketdi."),
            ("Taom", 5, "Moshxo‘rdaga qatiqni alohida berishdi. Tuzini o‘zim moslab oldim."),
            ("Porsiya", 4, "Yarim kosa lag‘mon borligini peshtaxtadagi yozuvdan bildim. Yengil tushlikka yetdi."),
            ("Olib ketish", 2, "Qog‘oz xaltada bug‘ yig‘ilib, uyga yetguncha somsalar yumshab qolibdi."),
            ("Zal", 3, "Oltita bo‘lib borgan edik. Alohida ikki stolga bo‘linishga to‘g‘ri keldi."),
            ("Menyu", 4, "Ko‘k somsa erta tugabdi. Kartoshkali variantini oldim, ichida zira bor ekan."),
            ("Narx", 4, "Salatning kichik porsiyasini ham sotishadi. Yolg‘iz kelganimga juda qo‘l keldi."),
            ("Xizmat", 5, "Choynakni stolga ag‘darib yubordik. Xodim sochiq bilan yangi choyni birga olib keldi."),
            ("Avtoturargoh", 2, "Old tomondagi uchta joy band edi. Mashinani keyingi ko‘chada qoldirdim."),
        ],
    ),
    _place(
        8, "Qahva va qog‘oz", "Toshkent", "Qahvaxona", (41.32, 69.26), "food",
        "Mutolaa burchagi, umumiy kitob javoni va qahva peshtaxtasi bor kafe.",
        ["Ichimlikni peshtaxtadan tanlang.", "Ishlash uchun orqa xonadagi rozetkali joyni so‘rang.",
         "Chiqishda kitobingizni almashuv javoniga qo‘yishingiz mumkin."],
        (10, 58, 0, 0, 4),
        [
            ("Qahva", 5, "Filtr qahvadan ikki nav tanlatishdi. Mevali ta’mlisini oldim, sut qo‘shmadim.", "food"),
            ("Internet", 4, "Noutbukdan katta fayl yuborib oldim. Wi-Fi parolini chekdan topasiz."),
            ("Elektr", 3, "Deraza yonidagi stolda rozetka yo‘q ekan. Quvvatlagichimni orqa zalga uladim."),
            ("Menyu", 4, "Suli sutli latte uchun qo‘shimcha haqni buyurtma paytida aytishdi."),
            ("Kitoblar", 5, "O‘zim bilan olib kelgan qissamni javondagi yangi hikoyalar to‘plamiga almashtirdim."),
            ("Shovqin", 2, "Qahva maydalagich yonidagi stolni tanlab xato qildim. Kitobga diqqatim bo‘lindi."),
            ("Shirinlik", 4, "Sabzili pirogning bo‘lagi juda katta. Ikkimiz bitta olib bo‘lishdik."),
            ("Qulaylik", 5, "Yolg‘iz o‘tirish uchun devorga qaragan to‘rtta kichik stol bor. Lampa ham qo‘yishgan."),
            ("Ish vaqti", 3, "Yopilishdan yarim soat oldin oshxona buyurtma olishni to‘xtatibdi. Faqat choy oldim."),
            ("Kirish", 4, "Aravachani ichkariga olib kirish uchun yon eshikni ochib berishdi."),
        ],
    ),
    _place(
        9, "Moviy bo‘sag‘a", "Samarqand", "Mehmonxona", (39.65, 66.96), "room",
        "Ichki hovlili mehmonxona. Ikki kishilik xonalar va erta nonushta.",
        ["Yetib kelish vaqtingizni ma’lum qiling.", "Hovli tomondagi xonalarni solishtiring.",
         "Ertalab jo‘nash uchun nonushta qutisini buyurtma qiling."],
        (32, 88, 0, 290, 12),
        [
            ("Xona", 5, "Hovli tarafdagi xonada ikki alohida karavot bor. Zaryadlash joyi ikkalasiga ham yaqin.", "room"),
            ("Uyqu", 3, "Ko‘cha tomonda mashinalar ovozi eshitildi. Yopiq deraza bilan ancha tinchidi."),
            ("Nonushta", 5, "Poyezdimiz erta edi. Tuxum, non va olmani qutiga solib berishdi.", "food"),
            ("Yuk", 4, "Ro‘yxatdan o‘tishdan oldin yukimizni qoldirib, piyoda aylanib keldik."),
            ("Tozalik", 4, "Hammom polida suv tez ketdi. Sochiqlar ozoda va qalin edi."),
            ("Internet", 2, "Yuqori qavatdagi xonamda aloqa uzilaverdi. Ishimni pastdagi divanda tugatdim."),
            ("Kirish", 3, "Taksi tor ko‘chaga kirmadi. Chamadon bilan uch daqiqa yurdik."),
            ("Xizmat", 5, "Xodim vokzalgacha ertalabki mashinani kelishib, narxini oldindan aytdi."),
            ("Oila", 4, "Bola uchun qo‘shimcha karavot qo‘yilgach xonada yuradigan joy ozroq qoldi."),
            ("Narx", 4, "Ikki kecha qoldik. Hisobdan nonushta narxi xona haqiga kirishini ko‘rdik.", "", (45, 156, 0, 580, 15)),
        ],
    ),
    _place(
        10, "Suv yo‘li", "Toshkent", "Basseyn", (41.31, 69.28), "pool",
        "Yopiq basseyn, bolalar uchun sayoz yo‘lak va alohida dush xonalari.",
        ["Erkin suzish seansini aniqlang.", "Shapka, sochiq va shippak oling.",
         "Kiyim almashtirishga 15 daqiqa ajrating."],
        (20, 0, 85, 0, 10),
        [
            ("Kirish", 4, "Ertalabki seansga navbatsiz kirdim. Shapka kerak ekan, kassadan oldim."),
            ("Shkaf", 3, "Kalit bilaguzukda berildi. Katta sumkam pastki shkafga sig‘madi."),
            ("Bolalar", 5, "Sayoz yo‘lakda murabbiy qizimga taxta bilan suzishni ko‘rsatdi."),
            ("Yo‘laklar", 3, "Mashg‘ulot paytiga kelib qolibman, erkin suzish uchun ikki yo‘lak qoldi."),
            ("Dush", 4, "Issiq suv darrov keldi. Sovun olib borish kerak ekan."),
            ("Tozalik", 5, "Seanslar orasida xodimlar dush va polni yuvib chiqishdi."),
            ("Narx", 4, "Kirishga 85 ming, sochiq ijarasiga yana 10 ming berdim."),
            ("Kuzatish", 4, "O‘g‘limni oynali kutish joyidan kuzatdim, stul yetarli edi."),
            ("Harorat", 3, "Suzayotganda suv yaxshi, lekin chiqishda yo‘lak salqin ekan."),
            ("Transport", 5, "Avtobusdan tushib besh daqiqada yetib keldim. Kirish yon ko‘chada."),
        ],
    ),
]
