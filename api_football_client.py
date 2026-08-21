"""
Klient pre priamy API-Football (API-SPORTS) dashboard - https://dashboard.api-football.com
Ziska priemerne strelene/inkasovane goly tima doma a vonku za aktualnu sezonu.

Toto je priamy zdroj (nie cez RapidAPI) - jednoduchsia autentifikacia,
len jeden header s klucom. Registracia zdarma na dashboard.api-football.com.

Free tier ma limit 100 requestov/den - preto sa v app.py vysledky cachuju
(st.cache_data), aby sa rovnaky tim nepytal opakovane.
"""

import time

import requests

BASE_URL = "https://v3.football.api-sports.io"
PREMIER_LEAGUE_ID = 39

_MIN_INTERVAL = 1.2  # sekundy medzi requestami, aby sme nenarazili na rate limit
_last_request_time = 0.0


def _headers(api_key: str) -> dict:
    return {"x-apisports-key": api_key}


def _throttled_get(url: str, headers: dict, params: dict, timeout: int = 15) -> requests.Response:
    """GET s minimalnou pauzou medzi requestami a jednym opakovanim pri 429."""
    global _last_request_time
    elapsed = time.time() - _last_request_time
    if elapsed < _MIN_INTERVAL:
        time.sleep(_MIN_INTERVAL - elapsed)

    resp = requests.get(url, headers=headers, params=params, timeout=timeout)
    _last_request_time = time.time()

    if resp.status_code == 429:
        time.sleep(3)  # kratky backoff, potom jeden pokus navyse
        resp = requests.get(url, headers=headers, params=params, timeout=timeout)
        _last_request_time = time.time()

    return resp


class ApiFootballError(Exception):
    """Vyvolane pri neuspesnej odpovedi z API-Football, s citatelnym dovodom."""
    pass


def _check_response(resp: requests.Response, context: str):
    if resp.status_code == 401 or resp.status_code == 403:
        raise ApiFootballError(
            f"{context}: status {resp.status_code}. Odpoveď servera: {resp.text[:250]}"
        )
    if resp.status_code == 429:
        raise ApiFootballError(
            f"{context}: prekročený limit requestov (status 429). Odpoveď servera: {resp.text[:250]}"
        )
    if resp.status_code != 200:
        raise ApiFootballError(f"{context}: neočakávaná odpoveď (status {resp.status_code}): {resp.text[:250]}")

    # API-Football vracia aj pri chybnom kluci/parametroch HTTP 200, ale s neprazdnym "errors" poľom
    try:
        body = resp.json()
    except ValueError:
        return
    errors = body.get("errors")
    if errors:
        raise ApiFootballError(f"{context}: API vrátilo chybu: {errors}")


def find_team_id(api_key: str, team_name: str) -> int | None:
    """Vyhlada team_id podla nazvu tima (potrebne pre dalsie volania)."""
    resp = _throttled_get(
        f"{BASE_URL}/teams",
        headers=_headers(api_key),
        params={"search": team_name},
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
    resp = _throttled_get(
        f"{BASE_URL}/teams/statistics",
        headers=_headers(api_key),
        params={"team": team_id, "league": PREMIER_LEAGUE_ID, "season": season},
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
