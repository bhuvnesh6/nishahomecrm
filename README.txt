NISHA HOMES - CLONE CRM v12 FINAL (22 Dec 2026)
================================================
v11 ke saare features + LIVE Wirebase base.
Bhuvanesh ne 22 Dec ko actual base URL diya:
  https://wirebaseapi.sanjivanitechno.info/
Ye base code mein DEFAULT laga hai. .env mein
NISHA_WIREBASE_BASE bharoge to woh chalega (override),
khali chhoda to live default chalega.

v12 MEIN KYA HAI
----------------
1. WhatsApp Tracking screen: /whatsapp-tracking
   Sirf admin. Upar 4 count: Connected number, Kul
   number, Sent (gaye), Received (aaye).
2. Number status table: naam, number ke last-4,
   Connected / Not connected, har number ke sent/received.
3. QR connect: naam/session likho, "QR laao" dabao,
   phone WhatsApp > Linked devices se scan karo,
   phir status refresh karo.
4. Message tracking: incoming/outgoing filter.
   Poora number kahin nahi dikhta, sirf last-4.
5. SAFETY: WhatsApp message BHEJNE ka button/route
   hi nahi hai. Ye sirf tracking hai.
6. Publish Queue + AI Calls (v10) aur Watchdog sync
   (v9) waise hi chalte hain.
7. Health mein version 12 + wirebase_configured
   true/false + wirebase_base (live URL). Secret
   kahin dikhta nahi.

APPLY (purana tareeka, data safe)
--------------------------------
1. Server ki .env file mein SIRF secret jodo:
   NISHA_WIREBASE_KEY=<secret yahan bharo>
   Base bharne ki zaroorat nahi - live default hai.
   Secret group/chat mein kabhi mat bhejo.
   (Galti se placeholder your-domain.com bhar diya to
   system saaf mana kar dega, galat jagah call nahi jayegi.)
2. Phir chalao:
        docker compose up -d --build
Database project ke bahar hai, purana data delete nahi hoga.

CHECK
-----
        curl http://localhost:7899/api/backend/health
"version": 12, "wirebase_configured": true aur
"wirebase_base": "https://wirebaseapi.sanjivanitechno.info"
aana chahiye.
Phir admin login karke /whatsapp-tracking kholo,
Refresh dabakar status/count dekho.

SACH - JO ABHI CONFIRM NAHI
---------------------------
- Live base URL khul raha hai, par secret abhi server
  par bharna baaki hai, isliye asal API data par live
  test secret ke baad hoga. Mock (nakli API) test pass hai.
- Endpoint path default rakhe hain:
    GET  /api/whatsapp/sessions
    POST /api/whatsapp/qr
    GET  /api/whatsapp/messages
    GET  /api/whatsapp/stats
  Asal path alag ho to .env mein
  NISHA_WIREBASE_SESSIONS_PATH / _QR_PATH /
  _MESSAGES_PATH / _STATS_PATH badal do, code nahi.
- Facebook/Instagram isme nahi hai.
