# EDGE XI — Premier League value betting dashboard

Appka teraz vie dve veci:
- **Fáza 1** (vždy zapnutá): porovnáva kurzy naprieč viacerými bookmakermi
  (The Odds API) a hľadá, kde niektorý platí citeľne viac, než hovorí
  trhový konsenzus.
- **Fáza 2** (voliteľná, zapneš checkboxom): vlastný **Poissonov xG model**
  z priemerných golov tímov (**football-data.org** — trvalo zadarmo, na
  rozdiel od API-Football free tier, ktorý dáva len staré sezóny),
  porovnaný s trhom. Jedno volanie stiahne štatistiky všetkých 20 tímov
  naraz (tabuľka rozdelená na domáce/vonkajšie zápasy). Ak sa pre daný
  zápas nenájdu štatistiky (napr. tím novo postúpil a ešte nemá odohraný
  žiadny zápas), appka automaticky spadne späť na Fázu 1 pre ten zápas.

Veľkosť stávky sa vždy počíta cez ¼ Kelly criterion, zastropovanú na 10 %
banku, s minimálnou stávkou €0.50. Prah edge rastie s kurzom (pri
outsideroch appka vyžaduje výrazne väčší edge, kým tip navrhne).

## Nasadenie bez inštalácie — len cez prehliadač

### 1. Nahraj súbory na GitHub
1. Choď na **github.com**, prihlás sa.
2. Klikni **"New repository"** (zelené tlačidlo vpravo hore).
3. Daj mu meno napr. `edge-xi`, nastav ako **Public**, klikni **"Create repository"**.
4. Na stránke repozitára klikni **"uploading an existing file"** (alebo "Add file" → "Upload files").
5. Přetiahni tam všetky súbory z tohto priečinka (`app.py`, `model.py`,
   `odds_client.py`, `poisson_model.py`, `football_data_client.py`, `requirements.txt`).
   Ak tam ešte máš starý súbor `api_football_client.py`, zmaž ho (klikni naň
   v repozitári → ikona koša) — appka ho už nepoužíva.
6. Klikni **"Commit changes"**.

### 2. Nasaď appku na Streamlit Community Cloud
1. Choď na **share.streamlit.io**, prihlás sa cez GitHub účet.
2. Klikni **"New app"**.
3. Vyber svoj repozitár `edge-xi`, branch `main`, hlavný súbor `app.py`.
4. Klikni **"Deploy"**. O pár minút dostaneš verejnú URL adresu (napr.
   `edge-xi.streamlit.app`) — otvoríš ju v mobile aj na PC ako bežnú stránku.

### 3. Pridaj API kľúče (bezpečne, bez písania do kódu)
1. V Streamlit Cloud dashboarde klikni na appku → **"Settings" → "Secrets"**.
2. Vlož:
   ```
   ODDS_API_KEY = "tvoj-kluc-z-theoddsapi.com"
   FOOTBALL_DATA_API_KEY = "tvoj-kluc-z-football-data.org"
   ```
3. Ulož. Appka ich automaticky použije.

### 4. Zapni vlastný model
V appke v ľavom paneli zaškrtni **"Použiť vlastný xG/Poisson model"**.
Ak API-Football kľúč nezadáš, appka pokračuje len s Fázou 1
(cross-bookmaker porovnanie).

## História tipov a bank

Appka teraz ukladá tvoj bank a históriu tipov do databázy (`db.py`, SQLite
súbor `edge_xi.db`). Pri každom tipe (value aj istota) je tlačidlo
"📝 Zaznamenať", ktoré ho uloží ako otvorený. V sekcii "📊 História & Bank"
dole v appke ho potom označíš ako výhru/prehru — appka automaticky
prepočíta bank a zapíše ho do grafu vývoja.

**Dôležité obmedzenie:** databáza je len súbor v appke, nie externá služba.
Počas bežnej prevádzky vydrží, ale pri opätovnom nasadení appky (zmena kódu)
sa môže vynulovať. Pre naozaj trvalé uloženie by bolo treba externú
databázu (napr. Supabase) — dá sa doplniť neskôr, ak sa to ukáže potrebné.

## Čo príde v ďalšej fáze
- Databáza na históriu tipov a vývoj banku (teraz sa po zatvorení appky
  bank vynuluje na predvolenú hodnotu).
- Presnejší model — forma posledných zápasov namiesto celej sezóny,
  zranenia, Dixon-Coles korekcia pre nízke skóre.
- Live/in-play modul.

