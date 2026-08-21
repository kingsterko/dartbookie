# EDGE XI — Premier League value betting dashboard (Fáza 1)

Appka porovnáva kurzy naprieč viacerými bookmakermi (The Odds API) a hľadá,
kde niektorý bookmaker platí citeľne viac, než hovorí trhový konsenzus.
Veľkosť stávky sa počíta cez ¼ Kelly criterion, zastropovanú na 10 % banku,
s minimálnou stávkou €0.50.

## Nasadenie bez inštalácie — len cez prehliadač

### 1. Nahraj súbory na GitHub
1. Choď na **github.com**, prihlás sa.
2. Klikni **"New repository"** (zelené tlačidlo vpravo hore).
3. Daj mu meno napr. `edge-xi`, nastav ako **Public**, klikni **"Create repository"**.
4. Na stránke repozitára klikni **"uploading an existing file"** (alebo "Add file" → "Upload files").
5. Přetiahni tam všetky súbory z tohto priečinka (`app.py`, `model.py`,
   `odds_client.py`, `requirements.txt`).
6. Klikni **"Commit changes"**.

### 2. Nasaď appku na Streamlit Community Cloud
1. Choď na **share.streamlit.io**, prihlás sa cez GitHub účet.
2. Klikni **"New app"**.
3. Vyber svoj repozitár `edge-xi`, branch `main`, hlavný súbor `app.py`.
4. Klikni **"Deploy"**. O pár minút dostaneš verejnú URL adresu (napr.
   `edge-xi.streamlit.app`) — otvoríš ju v mobile aj na PC ako bežnú stránku.

### 3. Pridaj API kľúč (bezpečne, bez písania do kódu)
1. V Streamlit Cloud dashboarde klikni na appku → **"Settings" → "Secrets"**.
2. Vlož:
   ```
   ODDS_API_KEY = "tvoj-kluc-z-theoddsapi.com"
   ```
3. Ulož. Appka ho automaticky použije (nemusíš ho už zadávať v appke ručne).

## Čo appka teraz vie
- Stiahne najbližšie zápasy Premier League s kurzami od viacerých bookmakerov.
- Nájde zápasy, kde konkrétny bookmaker platí viac než trhový konsenzus.
- Vypočíta odporúčanú výšku stávky podľa banku, ktorý zadáš.

## Čo príde v ďalšej fáze
- Vlastný predikčný model (xG/Poisson) z API-Football namiesto len
  porovnávania bookmakerov medzi sebou.
- Databáza na históriu tipov a vývoj banku (teraz sa po zatvorení appky
  bank vynuluje na predvolenú hodnotu).
- Live/in-play modul.
