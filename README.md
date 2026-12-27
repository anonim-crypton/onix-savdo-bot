# PUBG Akkaunt Savdo Boti (Telegram)

PUBG Mobile akkauntlarini admin kafolati (smena) orqali xavfsiz oldi-sotdi qilish uchun Telegram chat bot.

## Asosiy imkoniyatlar
- **Ko'p rasmli e'lonlar va rasm karuseli (`◀️ Rasm` / `Rasm ▶️`):** Sotuvchi 10 tagacha rasm yuklaydi, xaridor va adminlar rasmlarni bitta xabar ichida oldinga/orqaga o'tkazib ko'radi.
- **Byudjet va kalit so'z bo'yicha qidiruv:** Xaridor byudjet oralig'ini yoki skin nomini tanlab, mos akkauntlarni `⬅️ Oldingi akk` / `Keyingi akk ➡️` tugmalari bilan ko'radi.
- **To'liq anonimlik:** E'londa sotuvchining `@username`, Telegram ID yoki telefon raqami ko'rsatilmaydi; matndagi havola/username'lar avtomatik yashiriladi.
- **Moderatsiya:** Har bir yangi e'lon avval adminlar tekshiruvidan o'tadi (`✅ Tasdiqlash` / `❌ Rad etish`).
- **5–6 ta admin navbat tizimi:** Buyurtma tushganda adminlar guruhiga boradi. Birinchi bo'lib «Buyurtmani olish» tugmasini bosgan admin bitimni band qiladi va unga xaridor hamda sotuvchining kontaktlari yuboriladi.
- **Komissiya va statistika:** Har bir yopilgan bitimda `$5 + $5 = $10` xizmat haqi qayd etiladi; bosh admin `/admin` orqali umumiy tushum va har bir admin natijasini ko'radi.

## Ishga tushirish
1. Kutubxonalarni o'rnating:
   ```bash
   pip install -r requirements.txt
   ```
2. `.env.example` faylidan `.env` nusxa oling va to'ldiring:
   - `BOT_TOKEN` — `@BotFather` dan olingan token
   - `SUPER_ADMIN_ID` — faqat bitta asosiy bosh admin Telegram ID si (qolgan yordamchi adminlar bot ichidan qo'shiladi)
   - `ADMIN_GROUP_ID` — ixtiyoriy: adminlar yopiq guruhi ID si (bo'sh qoldirilsa, buyurtmalar adminlarga shaxsiy chatga boradi)
3. Botni ishga tushiring:
   ```bash
   .\.venv\Scripts\python.exe main.py
   ```
