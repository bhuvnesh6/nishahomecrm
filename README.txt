NISHA HOMES - CLONE CRM v9 (21 Dec 2026)
=========================================
v8 ke saare features + Watchdog API sync.
Bhuvanesh ne read-only API ka base URL diya:
https://crm.nishahomes.com/api/public/v1/data

v9 MEIN NAYA KYA HAI
--------------------
1. Main CRM se leads aur inventory sync hoga.
   Ye sirf PADHTA hai - main CRM mein kuch nahi likhta.
2. Duplicate apne aap rukega: wahi lead dobara sync
   karne par nayi copy nahi banegi, purani update hogi.
3. Number masked aata hai, isliye synced lead par
   Call/WhatsApp nahi khulega - saaf message aayega
   "number masked hai". Ye jhooth nahi, sach hai.
4. Data par date ka label lagega: data kab ka hai,
   health aur sync status mein dikhega.

APPLY (purana tareeka, data safe)
--------------------------------
1. Server ki .env file mein ye 2 line jodo:
   NISHA_WATCHDOG_KEY=<key yahan bharo>
   NISHA_WATCHDOG_URL=https://crm.nishahomes.com/api/public/v1/data
   Key group/chat mein kabhi mat bhejo.
2. Phir chalao:
        docker compose up -d --build
Database project ke bahar hai, purana data delete nahi hoga.

CHECK
-----
        curl http://localhost:7899/api/backend/health
"version": 9 aur "watchdog_configured": true aana chahiye.
Phir CRM mein admin login karke sync chalao:
        POST /api/backend/sync/watchdog
Jawab mein added/updated/duplicates ki ginti aayegi.
Status dekhne ke liye: GET /api/backend/sync/status

SACH - JO ABHI NAHI HOGA
------------------------
- Synced lead ka poora number nahi aayega (masked hai),
  isliye Call/WhatsApp us par nahi khulega.
- Log/status wapas main CRM mein likhna abhi nahi hoga;
  uske liye write API chahiye, woh alag se aayegi.
- Facebook/Instagram connect Meta restriction par atka
  reh sakta hai.
