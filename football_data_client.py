"""
Klient pre football-data.org (https://www.football-data.org) - trvalo zadarmo,
10 requestov/minutu, pokryva aktualnu sezonu (na rozdiel od API-Football free,
ktory da len stare sezony).

Kluc: zaregistruj sa na football-data.org -> "Get started" -> token prijde emailom.

PRISTUP: namiesto priemeru golov za celu sezonu (kde ma zapas z 1. kola rovnaku
vahu ako vcerajsi) stahujeme JEDNOTLIVE zapasy (aktualnu + minulu sezonu naraz)
a pocitame VAZENY priemer s dorazom na najnovsie zapasy (exponencialny uhyb).
To ma dve vyhody:
1. Model reaguje na aktualnu formu, nie len na "priemer za rok".
2. Prechod medzi sezonami je plynuly - na zaciatku novej sezony automaticky
   siahne hlbsie do minulej, postupne ako pribudaju nove zapasy ich prirodzene
   nahradi, bez umeleho prepinania "tato sezona vs minula sezona".
"""

import requests

BASE_URL = "https://api.football-data.org/v4"
PREMIER_LEAGUE_CODE = "PL"

MAX_MATCHES_PER_VENUE = 8   # najviac tolkoto poslednych domacich/vonkajsich zapasov sa pouzije
RECENCY_DECAY = 0.90        # vaha n-teho najnovsieho zapasu = DECAY^n (0=najnovsi -> vaha 1.0)
MIN_MATCHES_PER_VENUE = 3   # pod tento pocet zapasov (doma/vonku) je vazeny priemer nespolahlivy


class FootballDataError(Exception):
    """Vyvolane pri neuspesnej odpovedi z football-data.org, s citatelnym dovodom."""
    pass


def _normalize(name: str) -> str:
    """Zjednoti nazvy timov naprieč zdrojmi (Odds API vs football-data.org)."""
    n = name.lower().strip()
    for suffix in [" fc", " afc", " football club", " f.c."]:
        if n.endswith(suffix):
            n = n[: -len(suffix)]
    return n.strip()


def _match_team(target_name: str, available_names: list[str]) -> str | None:
    """Najde najlepsiu zhodu nazvu tima medzi dvoma zdrojmi dat."""
    target = _normalize(target_name)
    for name in available_names:
        if _normalize(name) == target:
            return name
    for name in available_names:
        norm = _normalize(name)
        if target in norm or norm in target:
            return name
    return None


def _check_response(resp: requests.Response, context: str):
    if resp.status_code == 401 or resp.status_code == 403:
        raise FootballDataError(f"{context}: neplatný kľúč (status {resp.status_code}). Odpoveď: {resp.text[:200]}")
    if resp.status_code == 429:
        raise FootballDataError(f"{context}: prekročený limit 10 requestov/minútu, skús o chvíľu znova.")
    if resp.status_code != 200:
        raise FootballDataError(f"{context}: neočakávaná odpoveď (status {resp.status_code}): {resp.text[:200]}")


def fetch_season_matches(api_key: str, season: int) -> list[dict]:
    """
    Jednym requestom stiahne VSETKY odohrane zapasy danej sezony PL.
    Vrati [{"home_team":.., "away_team":.., "home_goals":.., "away_goals":.., "date":..}, ...]
    """
    resp = requests.get(
        f"{BASE_URL}/competitions/{PREMIER_LEAGUE_CODE}/matches",
        headers={"X-Auth-Token": api_key},
        params={"season": season, "status": "FINISHED"},
        timeout=20,
    )
    _check_response(resp, f"Zápasy sezóny {season}")

    out = []
    for m in resp.json().get("matches", []):
        ft = m.get("score", {}).get("fullTime", {})
        if ft.get("home") is None or ft.get("away") is None:
            continue
        out.append({
            "home_team": m["homeTeam"]["name"],
            "away_team": m["awayTeam"]["name"],
            "home_goals": ft["home"],
            "away_goals": ft["away"],
            "date": m.get("utcDate", ""),
        })
    return out


def build_match_index(matches: list[dict]) -> dict:
    """
    Zoradi zapasy od najnovsieho a rozdeli ich per tim/domace-vonkajsie.
    Vrati {team_name: {"home": [{"scored":.., "conceded":.., "date":..}, ...],  # najnovsi prvy
                        "away": [...]}}
    Vstup moze obsahovat zapasy z viacerych sezon naraz (aktualna+minula) -
    zoradenim podla datumu sa prirodzene poskladaju od najnovsich.
    """
    idx = {}
    for m in sorted(matches, key=lambda m: m["date"], reverse=True):
        idx.setdefault(m["home_team"], {"home": [], "away": []})["home"].append(
            {"scored": m["home_goals"], "conceded": m["away_goals"], "date": m["date"]}
        )
        idx.setdefault(m["away_team"], {"home": [], "away": []})["away"].append(
            {"scored": m["away_goals"], "conceded": m["home_goals"], "date": m["date"]}
        )
    return idx


def _weighted_avg(matches: list[dict], key: str, decay: float) -> float:
    weights = [decay ** i for i in range(len(matches))]
    total_w = sum(weights)
    return sum(w * m[key] for w, m in zip(weights, matches)) / total_w


def weighted_stats_for_team(match_index: dict, team_name: str,
                             max_matches: int = MAX_MATCHES_PER_VENUE,
                             decay: float = RECENCY_DECAY,
                             min_matches: int = MIN_MATCHES_PER_VENUE) -> dict | None:
    """
    Vypocita vazeny priemer golov tima (posledne zapasy vazia viac).
    Vrati None, ak tim nema dost zapasov (doma aj vonku) - nedostatocny vzorok.
    """
    match = _match_team(team_name, list(match_index.keys()))
    if not match:
        return None

    home = match_index[match]["home"][:max_matches]
    away = match_index[match]["away"][:max_matches]
    if len(home) < min_matches or len(away) < min_matches:
        return None

    return {
        "scored_home": _weighted_avg(home, "scored", decay),
        "conceded_home": _weighted_avg(home, "conceded", decay),
        "scored_away": _weighted_avg(away, "scored", decay),
        "conceded_away": _weighted_avg(away, "conceded", decay),
        "sample_home": len(home),
        "sample_away": len(away),
    }
