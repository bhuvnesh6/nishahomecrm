NISHA HOMES - CLONE CRM v13 (23 Dec 2026)
==========================================
v12 ke saare features + worker confusion ka fix.

WORKER - SAHI BAAT
------------------
Is pack mein alag 'worker' service hai hi nahi.
Gunicorn ke 2 workers isi nisha-homes-backend
container ke andar chalte hain. Isliye
'docker compose up -d worker' chalega nahi -
yeh purani galat instruction thi, sorry.

START (exact step)
------------------
1. Purani .env aur data folder waise hi rakho,
   delete mat karo. Secret group mein mat bhejo.
2. Project folder se chalao:
        docker compose up -d --build
3. Phir check karo:
        docker compose ps
        curl http://localhost:7899/api/backend/health

HEALTH MEIN KYA AANA CHAHIYE
----------------------------
"version": 13
"worker": {"mode": "gunicorn-inside-backend",
           "separate_worker_service": false}
"env_configured": watchdog / publish / wirebase / api
  - sirf true/false aayega, secret kabhi nahi dikhega.
  - jo false hai, uski value .env mein nahi mili.
    Value bharne ke baad phir:
        docker compose up -d --build

AGAR PHIR BHI NA CHALE
----------------------
Sirf ye bhejo (secret hide karke):
        docker compose ps
        docker compose logs --tail=50 nisha-homes-backend
Health ka screenshot bhi bhejo. Secret mat bhejo.

v12 WALE FEATURES WAISE HI HAIN
-------------------------------
WhatsApp Tracking (/whatsapp-tracking, sirf admin,
number sirf last-4, message bhejne ka route nahi),
Publish Queue, AI Calls, Watchdog sync.
Wirebase live base default hai:
  https://wirebaseapi.sanjivanitechno.info/
.env mein NISHA_WIREBASE_BASE bharoge to override hoga.
Facebook/Instagram isme nahi hai.
