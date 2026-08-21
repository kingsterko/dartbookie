"""
Kliet pre The Odds API (https://the-odds-api.com) - staci free tier (500 requestov/mesiac).
Stahuje najblizsie zapasy Premier League s kurzami 1X2 od viacerych bookmakerov.
"""

import requests

BASE_URL = "https://api.the-odds-api.com/v4/sports/soccer_epl/odds"


def fetch_epl_odds(api_key: str, region: str = "uk") -> list[dict]:
    """
    Vrati zoznam zapasov v tvare:
    [{
        "home": str, "away": str, "commence_time": str,
        "bookmakers": ["Bet365", ...],
        "odds": [{"h": 1.5, "d": 3.2, "a": 5.1}, ...]  # rovnaky poradie ako bookmakers
    }, ...]
    """
    params = {
        "apiKey": api_key,
        "regions": region,
        "markets": "h2h",
        "oddsFormat": "decimal",
    }
    resp = requests.get(BASE_URL, params=params, timeout=15)
    resp.raise_for_status()
    events = resp.json()

    matches = []
    for event in events:
        home = event.get("home_team")
        away = event.get("away_team")
        bookmakers = []
        odds_list = []

        for bm in event.get("bookmakers", []):
            h2h = next((m for m in bm.get("markets", []) if m["key"] == "h2h"), None)
            if not h2h:
                continue
            outcomes = {o["name"]: o["price"] for o in h2h["outcomes"]}
            if home not in outcomes or away not in outcomes or "Draw" not in outcomes:
                continue
            bookmakers.append(bm.get("title", "?"))
            odds_list.append({"h": outcomes[home], "d": outcomes["Draw"], "a": outcomes[away]})

        matches.append({
            "home": home,
            "away": away,
            "commence_time": event.get("commence_time"),
            "bookmakers": bookmakers,
            "odds": odds_list,
        })
    return matches
