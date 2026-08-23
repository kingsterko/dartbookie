"""
EDGE XI - analyticka logika (Faza 1: cross-bookmaker value detection)

Zatial nemame vlastny predikcny model (xG/Poisson) - ten pridame v Faze 2,
ked napojime API-Football. V tejto faze pouzivame "trhovy konsenzus"
(priemer pravdepodobnosti naprieč vsetkymi bookmakermi z Odds API) ako
nas najlepsi odhad skutocnej pravdepodobnosti a hladame bookmakera,
ktory plati citelne viac, nez tento konsenzus hovori, ze by mal.

Tato logika presne kopiruje pravidla, ktore sme si odsuhlasili v dizajne:
- prah edge rastie s kurzom (pri outsideroch vyzadujeme vyssi edge)
- velkost stavky = 1/4 Kelly, zastropovana na 10 % banku, min. €0.50
"""

from dataclasses import dataclass


def implied_probs(odds: dict) -> dict:
    """Prevedie desatinne kurze {h, d, a} na pravdepodobnosti (odstrani overround)."""
    raw = {k: 1.0 / v for k, v in odds.items()}
    total = sum(raw.values())
    return {k: (v / total) * 100 for k, v in raw.items()}


def consensus_probs(bookmaker_odds_list: list[dict], keys: tuple = ("h", "d", "a")) -> dict:
    """Spriemeruje vig-odstranene pravdepodobnosti naprieč vsetkymi bookmakermi (pre lubovolny trh)."""
    if not bookmaker_odds_list:
        return {}
    sums = {k: 0.0 for k in keys}
    for odds in bookmaker_odds_list:
        probs = implied_probs(odds)
        for k in keys:
            sums[k] += probs[k]
    n = len(bookmaker_odds_list)
    return {k: v / n for k, v in sums.items()}


def best_price(bookmaker_odds_list: list[dict], bookmaker_names: list[str],
                keys: tuple = ("h", "d", "a")) -> dict:
    """Pre kazdy vysledok najde bookmakera s najvyssim kurzom (= najnizsia implikovana pravdepodobnost)."""
    best = {}
    for k in keys:
        idx_max = max(range(len(bookmaker_odds_list)), key=lambda i: bookmaker_odds_list[i][k])
        best[k] = {
            "odds": bookmaker_odds_list[idx_max][k],
            "bookmaker": bookmaker_names[idx_max],
        }
    return best


def min_edge_for_odds(odds: float) -> float:
    """Cim vyssi kurz, tym vyssi edge appka vyzaduje (favorit +3 %, outsider 8+ +12-20 %)."""
    return 3 + max(0, odds - 2) * 2


def recommend_stake(edge_pct: float, odds: float, model_prob_pct: float, bank: float,
                     kelly_fraction: float = 0.25, cap_pct: float = 0.10,
                     min_stake: float = 0.50) -> float:
    """1/4 Kelly criterion, zastropovane na cap_pct banku, zdola na min_stake."""
    threshold = min_edge_for_odds(odds)
    if edge_pct < threshold:
        return 0.0

    p = model_prob_pct / 100
    b = odds - 1
    if b <= 0:
        return 0.0
    kelly = (b * p - (1 - p)) / b
    if kelly <= 0:
        return 0.0

    raw_stake = min(kelly * kelly_fraction * bank, bank * cap_pct)
    if raw_stake <= 0:
        return 0.0
    stake = max(raw_stake, min_stake)
    return round(min(stake, bank * cap_pct, bank), 2)


def per_outcome_analysis(own_model_probs: dict | None, bookmaker_odds_list: list[dict],
                          bookmaker_names: list[str]) -> tuple[dict, dict]:
    """
    Pre kazdy vysledok (h/d/a) spocita najlepsi dostupny kurz, trhovy konsenzus,
    a (ak mame vlastny model) jeho odhad "stiahnuty" k trhu podla dovery.
    Bez vlastneho modelu (own_model_probs=None) sa pouzije priamo trhovy konsenzus -
    stale zmysluplne cislo ("čo si trh naozaj mysli"), len bez vlastnej pridanej hodnoty.
    Vrati (per_outcome, market_consensus).
    """
    market = consensus_probs(bookmaker_odds_list)
    best = best_price(bookmaker_odds_list, bookmaker_names)

    per_outcome = {}
    for k in ["h", "d", "a"]:
        odds = best[k]["odds"]
        implied_single = (1 / odds) * 100
        if own_model_probs:
            model_prob = adjusted_prob(own_model_probs[k], market[k], odds)
        else:
            model_prob = market[k]
        per_outcome[k] = {
            "odds": odds,
            "bookmaker": best[k]["bookmaker"],
            "market_prob": round(market[k], 1),
            "model_prob": round(model_prob, 1),
            "edge": round(model_prob - implied_single, 1),
            "threshold": round(min_edge_for_odds(odds), 1),
        }
    return per_outcome, market


def confidence_pick(per_outcome: dict, min_confidence: float = 55.0, labels: dict | None = None) -> dict | None:
    """
    Vyberie samostatny vysledok s najvyssou pravdepodobnostou podla modelu -
    "ista" stavka na favorita, aj ked edge je maly alebo mierne zaporny.
    Cielom nie je hladat value, ale hladat vysoku sancu na trafenie.
    Funguje pre lubovolny trh (1X2 aj Nad/Pod) - labels default na OUTCOME_LABEL (h/d/a).
    """
    labels = labels or OUTCOME_LABEL
    best_k = max(per_outcome, key=lambda k: per_outcome[k]["model_prob"])
    info = per_outcome[best_k]
    if info["model_prob"] < min_confidence:
        return None
    return {"key": best_k, "outcome": labels[best_k], **info}


DOUBLE_CHANCE_LABEL = {"1X": "Domáci alebo remíza", "12": "Domáci alebo hostia", "X2": "Remíza alebo hostia"}
_DOUBLE_CHANCE_COMBOS = {"1X": ("h", "d"), "12": ("h", "a"), "X2": ("d", "a")}


def double_chance_pick(per_outcome: dict, market: dict) -> dict | None:
    """
    Skombinuje dva vysledky s najvyssou spolocnou pravdepodobnostou (1X / 12 / X2) -
    este vyssia sanca na trafenie nez samotny favorit, za cenu nizsieho kurzu.
    Kurz dvojsance The Odds API priamo neposkytuje, preto ho odhadneme z trhoveho
    konsenzu (1 / sucet pravdepodobnosti oboch vysledkov) - je to priblizna, "fer"
    hodnota, skutocny kurz u bookmakera sa moze mierne lisit (zvycajne mierne nizsi).
    """
    best_label, best_prob = None, -1.0
    for label, (k1, k2) in _DOUBLE_CHANCE_COMBOS.items():
        prob = per_outcome[k1]["model_prob"] + per_outcome[k2]["model_prob"]
        if prob > best_prob:
            best_prob, best_label = prob, label

    if best_label is None:
        return None

    k1, k2 = _DOUBLE_CHANCE_COMBOS[best_label]
    market_prob_sum = market[k1] + market[k2]
    if market_prob_sum <= 0:
        return None

    estimated_odds = 100 / market_prob_sum
    return {
        "label": best_label,
        "description": DOUBLE_CHANCE_LABEL[best_label],
        "model_prob": round(min(best_prob, 99.0), 1),
        "estimated_odds": round(estimated_odds, 2),
    }


@dataclass
class ValueTip:
    match: str
    outcome: str          # "Domáci" / "Remíza" / "Hostia"
    bookmaker: str
    odds: float
    consensus_prob: float
    edge: float
    threshold: float
    stake: float


OUTCOME_LABEL = {"h": "Domáci", "d": "Remíza", "a": "Hostia"}


def trust_factor(odds: float) -> float:
    """Dovera vo vlastny model klesa pri vyssich kurzoch (menej dat, vacsia neistota u outsiderov)."""
    t = 1 - max(0, odds - 1.5) * 0.09
    return min(1.0, max(0.3, t))


def adjusted_prob(model_pct: float, market_pct: float, odds: float) -> float:
    """'Stiahne' odhad vlastneho modelu blizsie k trhovej cene podla dovery pri danom kurze."""
    trust = trust_factor(odds)
    return market_pct + (model_pct - market_pct) * trust


def analyze_match_with_model(home: str, away: str, own_model_probs: dict,
                              bookmaker_odds_list: list[dict], bookmaker_names: list[str],
                              bank: float) -> list[ValueTip]:
    """
    Rovnake ako analyze_match, ale namiesto cross-bookmaker konsenzu pouziva
    nas vlastny Poissonov model (own_model_probs = {'h':.., 'd':.., 'a':..}),
    ktory sa pred porovnanim s trhom "stiahne" k trhovej cene podla dovery.
    """
    if len(bookmaker_odds_list) < 3:
        return []

    market = consensus_probs(bookmaker_odds_list)
    best = best_price(bookmaker_odds_list, bookmaker_names)

    tips = []
    for k in ["h", "d", "a"]:
        odds = best[k]["odds"]
        implied_single = (1 / odds) * 100
        adj = adjusted_prob(own_model_probs[k], market[k], odds)
        edge = adj - implied_single
        threshold = min_edge_for_odds(odds)
        if edge < threshold:
            continue
        stake = recommend_stake(edge, odds, adj, bank)
        if stake <= 0:
            continue
        tips.append(ValueTip(
            match=f"{home} vs {away}",
            outcome=OUTCOME_LABEL[k],
            bookmaker=best[k]["bookmaker"],
            odds=odds,
            consensus_prob=round(adj, 1),
            edge=round(edge, 1),
            threshold=round(threshold, 1),
            stake=stake,
        ))
    return tips


def analyze_market_generic(match_label: str, odds_list: list[dict], names: list[str],
                            bank: float, keys: tuple, labels: dict,
                            own_model_probs: dict | None = None) -> list[ValueTip]:
    """
    Rovnaka value-tip logika ako analyze_match/analyze_match_with_model, ale
    zovseobecnena na lubovolny trh (napr. Nad/Pod 2.5 golu: keys=('over','under')).
    """
    if len(odds_list) < 3:
        return []

    market = consensus_probs(odds_list, keys=keys)
    best = best_price(odds_list, names, keys=keys)

    tips = []
    for k in keys:
        odds = best[k]["odds"]
        implied_single = (1 / odds) * 100
        model_prob = adjusted_prob(own_model_probs[k], market[k], odds) if own_model_probs else market[k]
        edge = model_prob - implied_single
        threshold = min_edge_for_odds(odds)
        if edge < threshold:
            continue
        stake = recommend_stake(edge, odds, model_prob, bank)
        if stake <= 0:
            continue
        tips.append(ValueTip(
            match=match_label,
            outcome=labels[k],
            bookmaker=best[k]["bookmaker"],
            odds=odds,
            consensus_prob=round(model_prob, 1),
            edge=round(edge, 1),
            threshold=round(threshold, 1),
            stake=stake,
        ))
    return tips


def per_outcome_analysis_generic(own_model_probs: dict | None, odds_list: list[dict],
                                  names: list[str], keys: tuple) -> dict:
    """Ako per_outcome_analysis, ale pre lubovolny trh (napr. Nad/Pod 2.5 golu)."""
    market = consensus_probs(odds_list, keys=keys)
    best = best_price(odds_list, names, keys=keys)

    per_outcome = {}
    for k in keys:
        odds = best[k]["odds"]
        implied_single = (1 / odds) * 100
        model_prob = adjusted_prob(own_model_probs[k], market[k], odds) if own_model_probs else market[k]
        per_outcome[k] = {
            "odds": odds,
            "bookmaker": best[k]["bookmaker"],
            "market_prob": round(market[k], 1),
            "model_prob": round(model_prob, 1),
            "edge": round(model_prob - implied_single, 1),
            "threshold": round(min_edge_for_odds(odds), 1),
        }
    return per_outcome


TOTALS_LABEL = {"over": "Nad 2.5 gólu", "under": "Pod 2.5 gólu"}


def analyze_match(home: str, away: str, bookmaker_odds_list: list[dict],
                   bookmaker_names: list[str], bank: float) -> list[ValueTip]:
    """Pre jeden zapas spocita konsenzus, najde najlepsie kurzy, a vrati tipy s pozitivnym edge."""
    if len(bookmaker_odds_list) < 3:
        # Pri menej ako 3 bookmakeroch je konsenzus nespolahlivy - preskocit.
        return []

    consensus = consensus_probs(bookmaker_odds_list)
    best = best_price(bookmaker_odds_list, bookmaker_names)

    tips = []
    for k in ["h", "d", "a"]:
        odds = best[k]["odds"]
        implied_single = (1 / odds) * 100
        edge = consensus[k] - implied_single
        threshold = min_edge_for_odds(odds)
        if edge < threshold:
            continue
        stake = recommend_stake(edge, odds, consensus[k], bank)
        if stake <= 0:
            continue
        tips.append(ValueTip(
            match=f"{home} vs {away}",
            outcome=OUTCOME_LABEL[k],
            bookmaker=best[k]["bookmaker"],
            odds=odds,
            consensus_prob=round(consensus[k], 1),
            edge=round(edge, 1),
            threshold=round(threshold, 1),
            stake=stake,
        ))
    return tips
