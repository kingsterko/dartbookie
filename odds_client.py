"""
Kliet pre The Odds API (https://the-odds-api.com) - staci free tier (500 requestov/mesiac).
Stahuje najblizsie zapasy Premier League s kurzami 1X2 aj nad/pod 2.5 golu
od viacerych bookmakerov.
"""

import requests

BASE_URL = "https://api.the-odds-api.com/v4/sports/soccer_epl/odds"
TOTALS_LINE = 2.5  # hlavna/najbeznejsia hranica pre "nad/pod" trh


def fetch_epl_odds(api_key: str, region: str = "uk") -> list[dict]:
    """
    Vrati zoznam zapasov v tvare:
    [{
        "home": str, "away": str, "commence_time": str,
        "bookmakers": ["Bet365", ...],
        "odds": [{"h": 1.5, "d": 3.2, "a": 5.1}, ...],       # 1X2, rovnaky poradie ako bookmakers
        "totals_bookmakers": ["Bet365", ...],
        "totals_odds": [{"over": 1.9, "under": 1.9}, ...],   # Nad/Pod 2.5 golu
    }, ...]
    """
    params = {
        "apiKey": api_key,
        "regions": region,
        "markets": "h2h,totals",
        "oddsFormat": "decimal",
    }
    resp = requests.get(BASE_URL, params=params, timeout=15)
    resp.raise_for_status()
    events = resp.json()

    matches = []
    for event in events:
        home = event.get("home_team")
        away = event.get("away_team")
        bookmakers, odds_list = [], []
        totals_bookmakers, totals_odds_list = [], []

        for bm in event.get("bookmakers", []):
            bm_title = bm.get("title", "?")

            h2h = next((m for m in bm.get("markets", []) if m["key"] == "h2h"), None)
            if h2h:
                outcomes = {o["name"]: o["price"] for o in h2h["outcomes"]}
                if home in outcomes and away in outcomes and "Draw" in outcomes:
                    bookmakers.append(bm_title)
                    odds_list.append({"h": outcomes[home], "d": outcomes["Draw"], "a": outcomes[away]})

            totals = next((m for m in bm.get("markets", []) if m["key"] == "totals"), None)
            if totals:
                line_outcomes = {
                    o["name"]: o["price"] for o in totals["outcomes"]
                    if o.get("point") == TOTALS_LINE
                }
                if "Over" in line_outcomes and "Under" in line_outcomes:
                    totals_bookmakers.append(bm_title)
                    totals_odds_list.append({"over": line_outcomes["Over"], "under": line_outcomes["Under"]})

        matches.append({
            "home": home,
            "away": away,
            "commence_time": event.get("commence_time"),
            "bookmakers": bookmakers,
            "odds": odds_list,
            "totals_bookmakers": totals_bookmakers,
            "totals_odds": totals_odds_list,
        })
    return matches
