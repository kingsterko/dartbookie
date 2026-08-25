"""
Klient pre football-data.org (https://www.football-data.org) - trvalo zadarmo,
10 requestov/minutu, pokryva aktualnu sezonu (na rozdiel od API-Football free,
ktory da len stare sezony).

Kluc: zaregistruj sa na football-data.org -> "Get started" -> token prijde emailom.

Vyhoda oproti API-Football: standings endpoint vrati TABULKU VSETKYCH TIMOV
naraz, rozdelenu na domace/vonkajsie zapasy (typ HOME/AWAY) - takze staci
JEDEN request na cely dashboard, nie jeden na kazdy tim.
"""

import requests

BASE_URL = "https://api.football-data.org/v4"
PREMIER_LEAGUE_CODE = "PL"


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


MIN_PLAYED_GAMES = 3  # pod tento pocet odohranych zapasov (doma/vonku) su priemery golov nespolahlive


def fetch_all_team_stats(api_key: str, season: int | None = None) -> dict:
    """
    Jednym requestom stiahne domace/vonkajsie priemery golov VSETKYCH timov v PL.
    Vrati {team_name: {"scored_home":.., "conceded_home":.., "scored_away":.., "conceded_away":..,
                        "played_home":.., "played_away":..}}
    """
    params = {}
    if season:
        params["season"] = season

    resp = requests.get(
        f"{BASE_URL}/competitions/{PREMIER_LEAGUE_CODE}/standings",
        headers={"X-Auth-Token": api_key},
        params=params,
        timeout=15,
    )

    if resp.status_code == 401 or resp.status_code == 403:
        raise FootballDataError(f"Neplatný kľúč (status {resp.status_code}). Odpoveď: {resp.text[:200]}")
    if resp.status_code == 429:
        raise FootballDataError("Prekročený limit 10 requestov/minútu, skús o chvíľu znova.")
    if resp.status_code != 200:
        raise FootballDataError(f"Neočakávaná odpoveď (status {resp.status_code}): {resp.text[:200]}")

    data = resp.json()
    standings = data.get("standings", [])

    home_table = next((s["table"] for s in standings if s.get("type") == "HOME"), None)
    away_table = next((s["table"] for s in standings if s.get("type") == "AWAY"), None)
    total_table = next((s["table"] for s in standings if s.get("type") == "TOTAL"), None)

    stats = {}

    if home_table and away_table:
        for row in home_table:
            name = row["team"]["name"]
            played = row["playedGames"]
            safe_played = max(played, 1)
            stats.setdefault(name, {})["scored_home"] = row["goalsFor"] / safe_played
            stats.setdefault(name, {})["conceded_home"] = row["goalsAgainst"] / safe_played
            stats.setdefault(name, {})["played_home"] = played
        for row in away_table:
            name = row["team"]["name"]
            played = row["playedGames"]
            safe_played = max(played, 1)
            stats.setdefault(name, {})["scored_away"] = row["goalsFor"] / safe_played
            stats.setdefault(name, {})["conceded_away"] = row["goalsAgainst"] / safe_played
            stats.setdefault(name, {})["played_away"] = played
    elif total_table:
        # Fallback: ak API nedava HOME/AWAY rozdelenie, pouzijeme celkovy priemer
        # pre obe (menej presne, ale funkcne).
        for row in total_table:
            name = row["team"]["name"]
            played = row["playedGames"]
            safe_played = max(played, 1)
            avg_for = row["goalsFor"] / safe_played
            avg_against = row["goalsAgainst"] / safe_played
            stats[name] = {
                "scored_home": avg_for, "conceded_home": avg_against,
                "scored_away": avg_for, "conceded_away": avg_against,
                "played_home": played, "played_away": played,
            }

    return stats


def get_team_stats(all_stats: dict, team_name: str, min_played: int = MIN_PLAYED_GAMES) -> dict | None:
    """
    Najde statistiky konkretneho tima (aj pri drobnej odlisnosti v nazve).
    Vrati None, ak ma tim menej nez min_played odohranych zapasov (doma alebo vonku) -
    pri takom malom vzorku by priemer golov bol nespolahlivy, radsej pouzit fallback.
    """
    match = _match_team(team_name, list(all_stats.keys()))
    if not match:
        return None
    stats = all_stats[match]
    if stats.get("played_home", 0) < min_played or stats.get("played_away", 0) < min_played:
        return None
    return stats


def get_team_stats_blended(current_stats: dict, previous_stats: dict, team_name: str,
                            min_played: int = MIN_PLAYED_GAMES) -> tuple[dict | None, str]:
    """
    Najprv skusi aktualnu sezonu (ak ma tim dost odohranych zapasov). Ak nie,
    skusi minulu sezonu (kompletna, takze ma vzdy dost dat) - relevantne najma
    na zaciatku novej sezony. Novo postupene timy sa v minulej PL sezone
    nenajdu (spravne - nefabrikujeme data odnikial), vtedy vracia (None, 'none').
    Vrati (stats, zdroj) kde zdroj je 'current' / 'previous' / 'none'.
    """
    current = get_team_stats(current_stats, team_name, min_played=min_played)
    if current:
        return current, "current"
    previous = get_team_stats(previous_stats, team_name, min_played=min_played)
    if previous:
        return previous, "previous"
    return None, "none"
