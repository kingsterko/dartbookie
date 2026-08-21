"""
Klient pre API-Football cez RapidAPI (https://rapidapi.com/api-sports/api/api-football).
Ziska priemerne strelene/inkasovane goly tima doma a vonku za aktualnu sezonu.

Free tier ma limit requestov/den - preto sa v app.py vysledky cachuju
(st.cache_data), aby sa rovnaky tim nepytal opakovane.
"""

import requests

BASE_URL = "https://api-football-v1.p.rapidapi.com/v3"
PREMIER_LEAGUE_ID = 39


def _headers(api_key: str) -> dict:
    return {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "api-football-v1.p.rapidapi.com",
    }


class ApiFootballError(Exception):
    """Vyvolane pri neuspesnej odpovedi z API-Football, s citatelnym dovodom."""
    pass


def _check_response(resp: requests.Response, context: str):
    if resp.status_code == 200:
        return
    if resp.status_code == 401 or resp.status_code == 403:
        raise ApiFootballError(
            f"{context}: neplatný kľúč alebo nie si prihlásený k správnemu plánu "
            f"(status {resp.status_code}). Skontroluj na rapidapi.com, že si klikol "
            f"'Subscribe' na free plán pre API-Football."
        )
    if resp.status_code == 429:
        raise ApiFootballError(
            f"{context}: prekročený denný limit requestov (status 429). "
            f"Skús to znova zajtra alebo znížiť počet zápasov."
        )
    raise ApiFootballError(f"{context}: neočakávaná odpoveď (status {resp.status_code}): {resp.text[:200]}")


def find_team_id(api_key: str, team_name: str) -> int | None:
    """Vyhlada team_id podla nazvu tima (potrebne pre dalsie volania)."""
    resp = requests.get(
        f"{BASE_URL}/teams",
        headers=_headers(api_key),
        params={"search": team_name},
        timeout=15,
    )
    _check_response(resp, f"Hľadanie tímu '{team_name}'")
    data = resp.json().get("response", [])
    if not data:
        return None
    return data[0]["team"]["id"]


def get_team_stats(api_key: str, team_id: int, season: int) -> dict | None:
    """
    Vrati priemerne goly tima doma/vonku za danu sezonu:
    {"scored_home": x, "conceded_home": x, "scored_away": x, "conceded_away": x}
    """
    resp = requests.get(
        f"{BASE_URL}/teams/statistics",
        headers=_headers(api_key),
        params={"team": team_id, "league": PREMIER_LEAGUE_ID, "season": season},
        timeout=15,
    )
    _check_response(resp, f"Štatistiky tímu (id={team_id})")
    data = resp.json().get("response")
    if not data:
        return None

    goals_for = data.get("goals", {}).get("for", {}).get("average", {})
    goals_against = data.get("goals", {}).get("against", {}).get("average", {})

    try:
        return {
            "scored_home": float(goals_for.get("home", 0) or 0),
            "conceded_home": float(goals_against.get("home", 0) or 0),
            "scored_away": float(goals_for.get("away", 0) or 0),
            "conceded_away": float(goals_against.get("away", 0) or 0),
        }
    except (TypeError, ValueError):
        return None


def get_team_stats_by_name(api_key: str, team_name: str, season: int) -> dict | None:
    """Skratka: najde team_id podla mena a rovno vrati statistiky."""
    team_id = find_team_id(api_key, team_name)
    if team_id is None:
        return None
    return get_team_stats(api_key, team_id, season)
