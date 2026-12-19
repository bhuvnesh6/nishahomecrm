NISHA HOMES - BACKEND PACK v7 (connect coding check fix, 19 Dec)
================================================================
Bhuvanesh bhaiya, coding dobara check ki. Do galti hamari mili:
1. v6 docker-compose mein environment wali ${...:-} lines
   env_file ki sahi value ko khali se daba sakti thi.
   v7 mein woh lines hata di - config sirf .env (env_file) se.
2. v6 README mein likha tha code .env seedha padh lega Docker
   mein bhi - galat tha, .env image mein jaati hi nahi.
   Docker mein config env_file se hi aayegi.

APPLY (sirf itna):
        v7 ki docker-compose.yml + nisha_backend.py project
        mein daalo (.env waisi ki waisi, chhedo mat)
        docker compose up -d --build
CHECK:
        curl http://localhost:7899/api/backend/health
"version": 7 aur "google_ready": true aana chahiye.
google_ready false aaye to .env docker-compose.yml ke saath
wale folder mein hai ya nahi, bas ye check karo.
Phir YouTube Connect dabao. Google par error aaye to error
ka screenshot bhej do - redirect_uri_mismatch aaye to Google
Console mein ye exact line honi chahiye:
        https://clonecrm.nishahomes.com/social/callback/google
Secret group/chat mein mat bhejo, mujhe bhi nahi.

----------------------------------------------------------------
Purani v6/v5 jaankari neeche hai (reference ke liye):
----------------------------------------------------------------
NISHA HOMES - BACKEND PACK v6 (.env config fix)
================================================
Bhuvanesh bhaiya, aap sahi pakde - galti hamari taraf thi.
v5 ke docker-compose.yml mein Google/Meta wali lines galti
se volumes ke neeche chali gayi thi, isliye aapki .env ki
values container tak pahunchi hi nahi aur screen par
"config abhi khali hai" aaya. Aapne .env sahi banayi thi.

v6 mein do fix hain:
1. docker-compose.yml mein saari config lines environment
   ke neeche kar di + env_file: .env jod diya.
2. Code ab .env file seedha bhi padhta hai - Docker env na
   mile tab bhi config mil jayegi. Secret kahin print nahi hota.

APPLY (sirf itna):
        git pull   (ya v6 pack ki files project mein daalo)
        docker compose up -d --build
Aapki .env file waisi ki waisi rahegi, dobara banani nahi hai.
Bas dhyaan: .env project folder mein ho, docker-compose.yml
ke saath, aur lines is naam se hon (bina space, bina quote):
        GOOGLE_CLIENT_ID=...
        GOOGLE_CLIENT_SECRET=...
        PUBLIC_BASE_URL=https://clonecrm.nishahomes.com

CHECK:
        curl http://localhost:7899/api/backend/health
"version": 6 aur social_config mein "google_ready": true
aana chahiye. Phir Social Media Studio mein YouTube par
Connect dabao - "ek step baki / config khali" wala message
nahi aana chahiye, seedha Google login khulega.
Secret group/chat mein mat bhejo, mujhe bhi nahi.
Jahan atko, bas woh line bhej do. Hal main dunga.

--------------------------------------------------------

NISHA HOMES - BACKEND PACK v5 (Social Connect functionality)
=============================================================
Bhuvanesh bhaiya, aapne bola tha next version mein account
connect ki functionality jodo, phir aap connect karoge.
v5 mein jod di hai. Aapko sirf apply + connect karna hai.

KYA JUDA HAI
------------
Social Media Studio screen par 4 Connect button asal OAuth
se kaam karte hain:
- YouTube          -> Google login (developer console wala)
- Google Business  -> Google login (wahi ek Google config)
- Facebook Page    -> Meta Graph API login
- Instagram        -> Meta Graph API login (Page se linked
                      Instagram Business account milega)
Connect ke baad account ka naam screen par dikhega, token
database (/data, project ke bahar) mein save hoga.
Disconnect button bhi hai. Password CRM mein save nahi hota.
Config khali ho ya Meta/Google mana kare to screen par saaf
wajah dikhegi - jhootha Connected kabhi nahi dikhega.
v4 ki saari cheezein waisi ki waisi hain (button, dialer,
bots, port 7899, database bahar).

STEP 1 - PACK APPLY KARO (purana tareeka)
-----------------------------------------
        git pull
        docker compose up -d --build
Data safe rahega (database project ke bahar hai).

STEP 2 - .env FILE BANAO (server par, ek baar)
----------------------------------------------
Pack mein .env.example hai. Usko copy karke .env banao
(project folder mein, docker-compose.yml ke saath) aur
ye values bharo:
        GOOGLE_CLIENT_ID=
        GOOGLE_CLIENT_SECRET=
        META_APP_ID=
        META_APP_SECRET=
        PUBLIC_BASE_URL=https://clonecrm.nishahomes.com
.env git mein kabhi commit nahi hogi (.gitignore mein hai).
Secret group/chat mein mat bhejo, mujhe bhi nahi.
Phir:   docker compose up -d --build

STEP 3 - GOOGLE CONSOLE MEIN REDIRECT URL PASTE KARO
----------------------------------------------------
Google Cloud Console > APIs & Services > Credentials >
apna OAuth client kholo > Authorized redirect URIs mein
ye ek line jodo:
        https://clonecrm.nishahomes.com/social/callback/google
Saath mein ye API enable rakho: YouTube Data API v3,
My Business Account Management API.
(Apna domain alag ho to PUBLIC_BASE_URL wala domain lagao.
Screen par bhi har account ke neeche redirect URL likha
aayega - wahi copy karna hai.)

STEP 4 - META APP MEIN REDIRECT URL PASTE KARO
----------------------------------------------
Meta App Dashboard > Facebook Login > Settings >
Valid OAuth Redirect URIs mein ye ek line jodo:
        https://clonecrm.nishahomes.com/social/callback/meta
Note: Meta developer account/app restricted hai to Meta
login par mana kar sakta hai. Woh wajah screen par saaf
dikhegi. Code taiyaar hai; restriction hate to wahi
Connect button bina code badle chal jayega.

STEP 5 - CONNECT KARO
---------------------
CRM kholo > Social Media Studio > har account par
Connect dabao > official login se permission do.
Wapas CRM par Connected + account naam dikhega.
Facebook/Instagram ke liye Page admin wale account se
login karna, aur Instagram Business account Page se
linked hona chahiye.

CHECK
-----
        curl http://localhost:7899/api/backend/health
"version": 5 aur social_config mein google_ready /
meta_ready true aana chahiye (config bharne ke baad).

SACH - JO ABHI NAHI HOGA
------------------------
- Connect ho jayega, token save ho jayega. Asal post
  bhejna agla step hai (connect ke baad jodega).
- Meta app restricted raha to Facebook/Instagram connect
  Meta ki taraf se rukega - screen par wajah dikhegi.

Jahan atko, group mein bas woh line/screenshot bhej do.
Hal main dunga. Dhanyavaad bhaiya.

---------------------------------------------------------

NISHA HOMES - BACKEND PACK v4 (Tool ke andar saare button)
=========================================================
Bhuvanesh bhaiya, aapne sahi bola tha - v3 mein tool ke andar
button nahi lage the. Woh sirf snapshot screen thi. v4 mein
theek kar diya hai:

UI purane CRM wali hi hai (cream background, navy upar wala
hissa, coral button, left drawer menu MENU/TOOLS wahi order).
Ab ye button asal mein kaam karte hain aur database mein
save hote hain:
- Upar right mein Add Lead button (form khulta hai, lead banti hai)
- Har lead card par Call - WA - Log - Edit chaaron button
  (Call = tel:+91 dialer, WA = wa.me chat, Copy Number bhi hai)
- Lead card ke teen-dot menu: Assign Lead, Mark Site Visit,
  AI Summary, Disable/Enable AI, Send Property, AI Recording,
  Call History, Delete Lead
- Search, Pooja/Meenu/Unassigned filter, Export (CSV download)
- Inventory mein Add Property, Publish/Unpublish, Delete,
  dealer Call/WA
- Bots 21 ke ON/OFF switch ab database mein save hote hain
- Social Media Studio ke Connect button status save karte hain
- Round Robin ON/OFF aur Next lead save hota hai
- AI Call Agent Pause/Resume, Site Visits list, Activity log

Ek badlav saaf likh raha hoon: v4 mein lead ka poora number
database mein save hota hai, kyunki bina poore number ke
Call/WA button dial hi nahi kar sakta. Number sirf login ke
baad dikhta hai, public link par nahi. Database project ke
bahar hi rahegi.

Jo hissa live connection ke bina nahi chal sakta (Google Sheet
import, Rohan recording, WhatsApp group webhook, asal social
post), wahan button dabane par saaf message aata hai -
jhootha "ho gaya" nahi dikhta.

Test karne ke liye wahi purana tareeka:
        pip install -r requirements.txt
        python3 app.py
        http://localhost:7899/backend-login
Login ke baad seedha CRM kholo:
        http://localhost:7899/control-panel

---------------------------------------------------------

NISHA HOMES - BACKEND PACK v3 (Default Admin + Local Run)
=========================================================
v2 mein default admin id/password nahi tha, isliye test login
nahi ho raha tha. v3 mein ye theek kar diya hai:

1. Default admin id/password alag file local_config.py mein hai.
   Ye file .gitignore mein hai - git mein kabhi commit nahi hogi.
   Password yahan README mein nahi likha hai, local_config.py
   khol ke dekho. Live karne se pehle password badal do aur
   local_config.py hata do.
2. Pehli baar chalane par default admin apne aap ban jayega
   (password hash hokar save hoga, plain kahin nahi dikhega).
3. Docker image mein local_config.py nahi jati (.dockerignore),
   isliye Docker/server par pehli baar /backend-setup se apna
   admin banao.

APNI MACHINE PAR TEST KARNA HAI (Python, bina Docker)
-----------------------------------------------------
Step 1: Pack wale folder mein jao.
Step 2: Ek baar ye chalao:
        pip install -r requirements.txt
Step 3: Server chalao:
        python3 app.py
Step 4: Browser mein kholo:
        http://localhost:7899/backend-login
        Id/password local_config.py wala use karo.
        Login ke baad admin screen khulegi:
        http://localhost:7899/backend-admin
        Health check: http://localhost:7899/api/backend/health
Step 5: Band karna ho to terminal mein Ctrl+C dabao.

Baaki Docker / git clone / git pull / port 7899 wali jaankari
neeche v2 wali hi hai, wohi chalegi.

---------------------------------------------------------

Bhuvanesh bhaiya, namaste.
Aapki chaar baatein is pack mein kar di hain:
1. Database project folder aur container ke BAHAR rahegi.
   git pull karne par data delete nahi hoga.
2. Dockerfile de diya hai, build command neeche hai.
3. Is README mein git clone aur git pull ke command hain.
4. Sirf ek port chalega: 7899. Koi aur port nahi.

Aapko sirf apply karna hai. Koi password mujhe nahi dena hai.

PACK MEIN KYA DIYA HAI - SAAF LIST
-----------------------------------
1. Dockerfile            - Docker image banane ki file
2. docker-compose.yml    - ek command mein chalane ke liye
3. app.py                - chalane wali main file (port 7899)
4. nisha_backend.py      - backend: database, login, lead,
                           inventory, bot ON/OFF, social status
5. requirements.txt      - Flask aur gunicorn
6. templates/            - login, admin, control panel,
                           dialer test ki screen
7. .gitignore            - database git mein kabhi nahi jayegi
8. .dockerignore         - database image mein kabhi nahi jayegi
9. README.txt            - ye wali file

DATABASE KAHAN RAHEGI - SABSE ZAROORI BAAT
------------------------------------------
Database is file mein rahegi:
        nisha-homes-data/nisha_backend.db

Ye folder project folder ke BAHAR hoga:
        server/
          nisha-homes-backend/     <- git wala project folder
          nisha-homes-data/        <- database yahan, bahar

Docker ke andar yehi folder /data naam se dikhega.
Isliye:
- git pull karne se database delete nahi hogi.
- Container delete / dobara banane se bhi data safe rahega.
- Purani CRM database ko ye bilkul nahi chhuti.
- Password hash hokar save hota hai, plain kahin nahi dikhta.
- v4 se lead ka poora number save hota hai (Call/WA ke liye),
  sirf login ke baad dikhta hai.

PEHLI BAAR CHALANA HAI - GIT CLONE + DOCKER
-------------------------------------------
Step 1: Server par code lao (repo ka address apna wala lagao):

        git clone <repo-ka-address> nisha-homes-backend
        cd nisha-homes-backend

Step 2: Data wala folder project ke bahar banao:

        mkdir -p ../nisha-homes-data

Step 3: Docker image banao:

        docker build -t nisha-homes-backend .

Step 4: Container chalao (sirf port 7899):

        docker run -d --name nisha-homes-backend --restart unless-stopped -p 7899:7899 -v "$(pwd)/../nisha-homes-data:/data" nisha-homes-backend

Step 5: Browser mein pehle ye link kholo:

        http://server-ka-address:7899/backend-setup

        Wahan apna admin naam aur password banao.
        Password sirf aapko pata hoga, mujhe mat bhejo.
        Phir ye link chalenge:
        - http://server-ka-address:7899/backend-admin
        - http://server-ka-address:7899/control-panel
        - http://server-ka-address:7899/dialer-test
        - http://server-ka-address:7899/api/backend/health

        Admin wala link Control Group mein bhej do.
        Aditya test karega. Password group mein mat bhejo.

AASAN RAASTA - DOCKER COMPOSE (chaaho to ye use karo)
------------------------------------------------------
Upar wale Step 3 aur 4 ki jagah sirf ek command:

        docker compose up -d --build

Data apne aap ../nisha-homes-data mein jayega.
Port sirf 7899 khulega.

UPDATE KARNA HAI - GIT PULL (data safe rahega)
----------------------------------------------
Jab naya code aaye, bas ye teen command:

        cd nisha-homes-backend
        git pull
        docker compose up -d --build

Ya bina compose ke:

        cd nisha-homes-backend
        git pull
        docker build -t nisha-homes-backend .
        docker rm -f nisha-homes-backend
        docker run -d --name nisha-homes-backend --restart unless-stopped -p 7899:7899 -v "$(pwd)/../nisha-homes-data:/data" nisha-homes-backend

Database ../nisha-homes-data mein hai, project ke bahar,
isliye git pull aur container dobara banne par bhi
leads, login, sab data waisa ka waisa rahega.

CHECK KARNE KE COMMAND
----------------------
        docker ps
        docker logs nisha-homes-backend
        curl http://localhost:7899/api/backend/health

Health mein "ok": true aur "port": 7899 aana chahiye.

KYA CHALEGA ABHI
----------------
1. Login chalega. Bina login admin/control panel nahi khulega.
2. Database chalegi - lead add, assign, status save.
3. Duplicate number ki lead nahi banegi.
4. Inventory add aur list chalegi.
5. 21 bot ki ON/OFF list database mein save hogi.
6. Social connect ka status save hoga.
7. Dialer test chalega - Call, WhatsApp, Copy Number.
8. Sirf port 7899 par chalega.

KYA BAAD MEIN HOGA (abhi nahi chalega, chhupaya nahi hai)
----------------------------------------------------------
- Purani CRM ka asli live data is nayi database mein lana
- Social media par asal post karna
- WhatsApp group se inventory apne aap aana
- Rohan call aur WhatsApp chatbot jodna

AGAR KAHIN ATKO
---------------
Group mein bas itna likh do kahan atke ho.
docker logs wala screenshot bhej do to aur achha.
Password mat bhejo. Hal main dunga.

Dhanyavaad bhaiya.
