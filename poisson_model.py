"""
Jednoduchy Poissonov model ocakavanych golov (standardny pristup vo futbalovej
analytike). Pouziva priemerne strelene/inkasovane goly tima doma/vonku
(z API-Football) a spocita pravdepodobnost vysledku 1X2.

Toto je vedomy kompromis medzi jednoduchostou a presnostou - neriesi napr.
zranenia, formu poslednych zapasov, ci taktiku. Je to solidny zaklad,
ktory sa da neskor vylepsovat (napr. vahovat posledne zapasy viac, pridat xG
namiesto realnych golov, Dixon-Coles korekciu pre nizke skore).
"""

import math

LEAGUE_AVG_GOALS = 1.4  # priemerny pocet golov na tim na zapas v PL (orientacne)


def poisson_pmf(k: int, lam: float) -> float:
    return (lam ** k * math.exp(-lam)) / math.factorial(k)


def expected_goals(home_scored_avg: float, home_conceded_avg: float,
                    away_scored_avg: float, away_conceded_avg: float,
                    league_avg: float = LEAGUE_AVG_GOALS) -> tuple[float, float]:
    """Ocakavane goly domaceho a hostujuceho tima na zaklade sily utoku/obrany."""
    home_attack = home_scored_avg / league_avg
    away_defense = away_conceded_avg / league_avg
    home_exp = home_attack * away_defense * league_avg

    away_attack = away_scored_avg / league_avg
    home_defense = home_conceded_avg / league_avg
    away_exp = away_attack * home_defense * league_avg

    return home_exp, away_exp


def match_probabilities(home_exp: float, away_exp: float, max_goals: int = 8) -> dict:
    """Poissonovo rozdelenie cez vsetky kombinacie skore -> P(vyhra/remiza/prehra domacich)."""
    h = d = a = 0.0
    for hg in range(max_goals + 1):
        for ag in range(max_goals + 1):
            p = poisson_pmf(hg, home_exp) * poisson_pmf(ag, away_exp)
            if hg > ag:
                h += p
            elif hg == ag:
                d += p
            else:
                a += p
    total = h + d + a  # takmer 1.0, drobna korekcia na okrajovej hodnote max_goals
    return {"h": h / total * 100, "d": d / total * 100, "a": a / total * 100}


def total_goals_probabilities(home_exp: float, away_exp: float, line: float = 2.5,
                               max_goals: int = 8) -> dict:
    """Poissonovo rozdelenie -> P(celkovy pocet golov nad/pod danou hranicou)."""
    over = under = 0.0
    for hg in range(max_goals + 1):
        for ag in range(max_goals + 1):
            p = poisson_pmf(hg, home_exp) * poisson_pmf(ag, away_exp)
            if hg + ag > line:
                over += p
            else:
                under += p
    total = over + under
    return {"over": over / total * 100, "under": under / total * 100}


def predict_match(home_stats: dict, away_stats: dict) -> dict:
    """
    home_stats/away_stats: {"scored_home": x, "conceded_home": x, "scored_away": x, "conceded_away": x}
    Pouzije scored_home/conceded_home pre domaci tim, scored_away/conceded_away pre hosti.
    Vrati aj 'over'/'under' (P nad/pod 2.5 golu) popri 1X2, aby sa dali oba trhy
    pocitat z jedneho spolocneho odhadu ocakavanych golov.
    """
    home_exp, away_exp = expected_goals(
        home_scored_avg=home_stats["scored_home"],
        home_conceded_avg=home_stats["conceded_home"],
        away_scored_avg=away_stats["scored_away"],
        away_conceded_avg=away_stats["conceded_away"],
    )
    probs = match_probabilities(home_exp, away_exp)
    probs.update(total_goals_probabilities(home_exp, away_exp))
    probs["home_exp_goals"] = round(home_exp, 2)
    probs["away_exp_goals"] = round(away_exp, 2)
    return probs
