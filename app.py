"""
EDGE XI - Premier League value betting dashboard
Spustenie lokalne: streamlit run app.py
Nasadenie: Streamlit Community Cloud (viz README.md)
"""

import streamlit as st
from datetime import datetime, date

from odds_client import fetch_epl_odds
from model import (
    analyze_match, analyze_match_with_model,
    per_outcome_analysis, confidence_pick, double_chance_pick,
    analyze_market_generic, per_outcome_analysis_generic, TOTALS_LABEL,
    OUTCOME_LABEL as OUTCOME_LABEL_DISPLAY,
)
from football_data_client import (
    fetch_season_matches, build_match_index, weighted_stats_for_team, FootballDataError,
)
from poisson_model import predict_match
import db

db.init_db()

st.set_page_config(page_title="EDGE XI", page_icon="⚽", layout="centered")

# ---------- Vizualny motiv (tmavy, zeleny akcent - rovnaky jazyk ako povodny navrh) ----------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700&family=JetBrains+Mono:wght@400;500;700&family=Inter:wght@400;500;600&display=swap');

:root {
    --bg: #0B0D0C; --surface: #111412; --border: #262B28;
    --text: #E8E6DD; --muted: #8A9088; --green: #3DFF7A; --amber: #FFB020; --red: #E23D28;
}
.stApp, [data-testid="stAppViewContainer"] { background-color: var(--bg); }
.stApp, .stApp p, .stApp li, .stApp span, .stApp label { font-family: 'Inter', sans-serif; color: var(--text); }
h1, h2, h3 { font-family: 'Oswald', sans-serif !important; letter-spacing: 0.01em; }
[data-testid="stSidebar"] { background-color: #0B0D0C; border-right: 1px solid var(--border); }
[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: var(--surface); border: 1px solid var(--border) !important;
    border-radius: 6px;
}
[data-testid="stMetricValue"] { font-family: 'JetBrains Mono', monospace; color: var(--green); }
[data-testid="stMetricDelta"] { font-family: 'JetBrains Mono', monospace; }
.stButton button {
    border-radius: 4px; border: 1px solid #3DFF7A66; color: var(--green); background: transparent;
    font-family: 'JetBrains Mono', monospace; font-size: 0.85rem;
}
.stButton button:hover { border-color: var(--green); background: #3DFF7A11; color: var(--green); }
button[kind="primary"] { background-color: var(--green) !important; color: #0B0D0C !important; border: none !important; font-weight: 600; }
[data-baseweb="tab-list"] { border-bottom: 1px solid var(--border); }
[data-baseweb="tab"] { font-family: 'Inter', sans-serif; color: var(--muted); }
[aria-selected="true"] { color: var(--green) !important; }
.stCaption, [data-testid="stCaptionContainer"] { color: var(--muted) !important; }
hr { border-color: var(--border) !important; }
.edge-badge { font-family: 'JetBrains Mono', monospace; font-size: 0.7rem; text-transform: uppercase;
    letter-spacing: 0.05em; padding: 2px 8px; border-radius: 3px; display: inline-block; }
.edge-badge-green { background: #3DFF7A22; color: var(--green); border: 1px solid #3DFF7A55; }
.edge-badge-muted { background: transparent; color: var(--muted); border: 1px solid var(--border); }
</style>
""", unsafe_allow_html=True)

st.markdown(
    "<h1 style='margin-bottom:0'>EDGE<span style='color:#3DFF7A'>XI</span></h1>"
    "<p style='color:#8A9088;margin-top:0'>Premier League &middot; value betting dashboard</p>",
    unsafe_allow_html=True,
)

# ---------- Ziskaj API kluce (zo secrets alebo rucne zadane) ----------
default_odds_key = st.secrets.get("ODDS_API_KEY", "") if hasattr(st, "secrets") else ""
default_football_key = st.secrets.get("FOOTBALL_DATA_API_KEY", "") if hasattr(st, "secrets") else ""

with st.sidebar:
    st.header("Nastavenia")
    api_key = st.text_input("The Odds API kľúč", value=default_odds_key, type="password")
    football_key = st.text_input("football-data.org kľúč (voliteľné)", value=default_football_key, type="password")
    use_own_model = st.checkbox(
        "Použiť vlastný xG/Poisson model",
        value=bool(football_key),
        help="Vyžaduje football-data.org kľúč. Bez neho appka porovnáva len bookmakerov medzi sebou.",
    )
    min_confidence = st.slider(
        "Min. istota pre 'favorit' tip (%)", min_value=50, max_value=85, value=55,
        help="Pod touto hranicou appka favorita vôbec neponúkne ako 'istý' tip.",
    )
    bank = db.get_current_bank()
    st.metric("Aktuálny bank", f"€{bank:.2f}")
    with st.expander("✏️ Ručne upraviť bank"):
        new_bank = st.number_input("Nová hodnota (€)", min_value=0.0, value=bank, step=0.5, key="manual_bank_input")
        if st.button("Uložiť novú hodnotu banku"):
            db.set_bank(new_bank, note="manuálna úprava")
            st.rerun()
    st.caption(
        "Bank a história tipov sa ukladajú do databázy appky. Pozor: pri opätovnom "
        "nasadení appky (zmena kódu) sa môžu vynulovať."
    )
    st.divider()
    if use_own_model:
        st.caption(
            "Vlastný Poissonov model počíta vážený priemer golov z posledných zápasov "
            "(najnovšie majú väčšiu váhu) — kombinuje aktuálnu aj minulú sezónu, takže sa "
            "plynulo prispôsobí, keď pribúdajú nové zápasy. Pri vyšších kurzoch appka odhadu "
            "modelu menej dôveruje a 'stiahne' ho bližšie k trhovej cene."
        )
    else:
        st.caption(
            "Appka porovnáva kurzy naprieč bookmakermi bez vlastného modelu. "
            "Zapni 'vlastný model' vyššie pre presnejšiu analýzu."
        )

if not api_key:
    st.info("Zadaj svoj The Odds API kľúč v ľavom paneli, aby appka mohla stiahnuť aktuálne kurzy.")
    st.stop()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_season_matches(_football_key: str, season: int):
    return fetch_season_matches(_football_key, season)


today = date.today()
current_season_start = today.year if today.month >= 7 else today.year - 1
previous_season_start = current_season_start - 1

if st.button("🔄 Načítať najbližšie zápasy a kurzy", type="primary"):
    st.session_state["refresh"] = True

if "refresh" not in st.session_state:
    st.session_state["refresh"] = True

if st.session_state.get("refresh"):
    with st.spinner("Sťahujem kurzy z The Odds API..."):
        try:
            fetched_matches = fetch_epl_odds(api_key)
            st.session_state["matches"] = fetched_matches
            st.session_state["refresh"] = False
        except Exception as e:
            st.error(f"Nepodarilo sa stiahnuť dáta: {e}")
            st.stop()

matches = st.session_state.get("matches", [])

if not matches:
    st.warning("Žiadne nadchádzajúce zápasy sa nenašli (alebo API vrátilo prázdny výsledok).")
    st.stop()

# ---------- Vazeny model: stiahni zapasy aktualnej + minulej sezony, postav index ----------
match_index = {}
model_error = None
if use_own_model and football_key:
    with st.spinner("Sťahujem odohrané zápasy PL (aktuálna + minulá sezóna)..."):
        try:
            combined = (
                cached_season_matches(football_key, current_season_start)
                + cached_season_matches(football_key, previous_season_start)
            )
            match_index = build_match_index(combined)
        except FootballDataError as e:
            model_error = str(e)

if model_error:
    st.warning(f"Vlastný model sa nepodarilo načítať, appka použije len porovnanie bookmakerov: {model_error}")

all_tips, totals_tips = [], []
confidence_entries, totals_confidence_entries = [], []
model_warnings = []
diagnostics = []

for m in matches:
    own_probs = None
    if use_own_model and football_key and match_index:
        home_stats = weighted_stats_for_team(match_index, m["home"])
        away_stats = weighted_stats_for_team(match_index, m["away"])
        if home_stats and away_stats:
            own_probs = predict_match(home_stats, away_stats)
        else:
            model_warnings.append(
                f"{m['home']} vs {m['away']}: nedostatok odohraných zápasov (aktuálna aj minulá "
                f"sezóna spolu) — napr. novo postúpený tím. Použil sa fallback."
            )

    match_label = f"{m['home']} vs {m['away']}"

    if len(m["odds"]) >= 3:
        if own_probs:
            tips = analyze_match_with_model(m["home"], m["away"], own_probs, m["odds"], m["bookmakers"], bank)
        else:
            tips = analyze_match(m["home"], m["away"], m["odds"], m["bookmakers"], bank)
        all_tips.extend(tips)

        per_outcome, market = per_outcome_analysis(own_probs, m["odds"], m["bookmakers"])
        conf = confidence_pick(per_outcome, min_confidence=min_confidence)
        dc = double_chance_pick(per_outcome, market)
        if conf or dc:
            confidence_entries.append({"match": match_label, "confidence": conf, "double_chance": dc})

        for k, info in per_outcome.items():
            diagnostics.append({
                "match": match_label, "trh": "1X2", "výsledok": OUTCOME_LABEL_DISPLAY.get(k, k),
                "kurz": info["odds"], "bookmaker": info["bookmaker"],
                "trh %": info["market_prob"], "model %": info["model_prob"],
                "edge": info["edge"], "prah": info["threshold"],
                "prešiel": "✅" if info["edge"] >= info["threshold"] else "—",
            })

    if len(m.get("totals_odds", [])) >= 3:
        own_totals = {"over": own_probs["over"], "under": own_probs["under"]} if own_probs else None
        t_tips = analyze_market_generic(
            f"{match_label} (Nad/Pod)", m["totals_odds"], m["totals_bookmakers"], bank,
            keys=("over", "under"), labels=TOTALS_LABEL, own_model_probs=own_totals,
        )
        totals_tips.extend(t_tips)

        t_per_outcome = per_outcome_analysis_generic(own_totals, m["totals_odds"], m["totals_bookmakers"], keys=("over", "under"))
        t_conf = confidence_pick(t_per_outcome, min_confidence=min_confidence, labels=TOTALS_LABEL)
        if t_conf:
            totals_confidence_entries.append({"match": match_label, "confidence": t_conf})

        for k, info in t_per_outcome.items():
            diagnostics.append({
                "match": match_label, "trh": "Nad/Pod", "výsledok": TOTALS_LABEL[k],
                "kurz": info["odds"], "bookmaker": info["bookmaker"],
                "trh %": info["market_prob"], "model %": info["model_prob"],
                "edge": info["edge"], "prah": info["threshold"],
                "prešiel": "✅" if info["edge"] >= info["threshold"] else "—",
            })

st.caption(f"Nájdených {len(matches)} zápasov · aktualizované {datetime.now().strftime('%H:%M')}")

tab_matches, tab_history = st.tabs(["⚽ Zápasy", "📊 História & Bank"])

with tab_matches:
    if model_warnings:
        with st.expander(f"⚠️ {len(model_warnings)} zápas(y) bez vlastného modelu (fallback na cross-bookmaker)"):
            for w in model_warnings:
                st.caption(w)

    st.subheader("💡 Value tipy")
    st.caption("Hľadá kurzy, ktoré platia viac, než hovorí odhadovaná pravdepodobnosť — menej časté výhry, ale s edge.")
    combined_value_tips = all_tips + totals_tips
    if not combined_value_tips:
        st.write("Momentálne žiadny zápas neprešiel prahom pre value tip. To je v poriadku — "
                 "znamená to, že trh je efektívne ocenený a appka správne nič neodporúča.")
    else:
        for t in sorted(combined_value_tips, key=lambda x: -x.edge):
            with st.container(border=True):
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**{t.match}**")
                    st.caption(f"{t.outcome} @ {t.bookmaker} · kurz {t.odds:.2f}")
                with col2:
                    st.metric("Edge", f"+{t.edge:.1f}%", delta=f"prah {t.threshold:.1f}%")
                st.write(f"Odporúčaná stávka: **€{t.stake:.2f}** ({t.stake / bank * 100:.1f}% banku)")
                if db.is_duplicate_open_tip(t.match, "value", t.outcome):
                    st.caption("✅ Už zaznamenané (čaká na vysporiadanie v Histórii).")
                else:
                    if st.button("📝 Zaznamenať túto stávku", key=f"value_{t.match}_{t.outcome}"):
                        db.log_tip(t.match, "value", t.outcome, t.bookmaker, t.odds, t.edge, t.stake)
                        st.rerun()

    with st.expander("🔍 Diagnostika — skutočné čísla za každým výsledkom (aj pod prahom)"):
        st.caption(
            "Ak sú stĺpce 'edge' a 'prah' blízko seba, bookmakeri sú si medzi sebou veľmi blízki "
            "(bežné pri veľkých ligách ako PL) — 'žiadny value tip' je vtedy správny výsledok, nie chyba."
        )
        if diagnostics:
            sorted_diag = sorted(diagnostics, key=lambda d: d["edge"] - d["prah"], reverse=True)
            st.dataframe(sorted_diag, use_container_width=True, hide_index=True)
        else:
            st.write("Žiadne dáta na zobrazenie.")

    st.divider()
    st.subheader("🎯 Isté tipy (vysoká pravdepodobnosť)")
    st.caption("Hľadá výsledky s najvyššou šancou na trafenie, aj keď kurz (a teda zisk) je menší.")
    if not confidence_entries and not totals_confidence_entries:
        st.write("Žiadny zápas zatiaľ nemá dostatočne istého favorita podľa nastaveného prahu vľavo.")
    else:
        for entry in confidence_entries:
            with st.container(border=True):
                st.markdown(f"**{entry['match']}**")
                col1, col2 = st.columns(2)
                with col1:
                    st.caption("Favorit (1 výsledok)")
                    c = entry["confidence"]
                    if c:
                        st.write(f"**{c['outcome']}** @ {c['odds']:.2f} ({c['bookmaker']})")
                        st.caption(f"Šanca podľa modelu: {c['model_prob']:.0f}% · edge {c['edge']:+.1f}%")
                        if db.is_duplicate_open_tip(entry["match"], "istota", c["outcome"]):
                            st.caption("✅ Už zaznamenané.")
                        else:
                            if st.button("📝 Zaznamenať", key=f"conf_{entry['match']}_{c['outcome']}"):
                                stake = max(round(bank * 0.02, 2), 0.5)
                                db.log_tip(entry["match"], "istota", c["outcome"], c["bookmaker"], c["odds"], c["edge"], stake)
                                st.rerun()
                    else:
                        st.write("Žiadny výsledok nedosahuje minimálnu istotu.")
                with col2:
                    st.caption("Dvojšanca (2 výsledky)")
                    dc = entry["double_chance"]
                    if dc:
                        st.write(f"**{dc['label']}** — {dc['description']}")
                        st.caption(
                            f"Šanca podľa modelu: {dc['model_prob']:.0f}% · odhadovaný kurz ~{dc['estimated_odds']:.2f} "
                            f"(over si u bookmakera, ide o odhad z trhu)"
                        )
                    else:
                        st.write("Dvojšancu sa nepodarilo odhadnúť.")

        if totals_confidence_entries:
            st.markdown("**⚽ Nad/Pod 2.5 gólu**")
            for entry in totals_confidence_entries:
                c = entry["confidence"]
                with st.container(border=True):
                    st.write(f"**{entry['match']}**: {c['outcome']} @ {c['odds']:.2f} ({c['bookmaker']})")
                    st.caption(f"Šanca podľa modelu: {c['model_prob']:.0f}% · edge {c['edge']:+.1f}%")
                    if db.is_duplicate_open_tip(entry["match"], "istota", c["outcome"]):
                        st.caption("✅ Už zaznamenané.")
                    else:
                        if st.button("📝 Zaznamenať", key=f"totals_conf_{entry['match']}_{c['outcome']}"):
                            stake = max(round(bank * 0.02, 2), 0.5)
                            db.log_tip(entry["match"], "istota", c["outcome"], c["bookmaker"], c["odds"], c["edge"], stake)
                            st.rerun()

    st.divider()
    st.subheader("📋 Všetky zápasy a kurzy")
    for m in matches:
        with st.expander(f"{m['home']} vs {m['away']} — {m['commence_time'][:16].replace('T', ' ')}"):
            if use_own_model and match_index:
                home_stats = weighted_stats_for_team(match_index, m["home"])
                away_stats = weighted_stats_for_team(match_index, m["away"])
                if home_stats and away_stats:
                    probs = predict_match(home_stats, away_stats)
                    st.caption(
                        f"xG model (vážené posledné zápasy — {home_stats['sample_home']}D/{home_stats['sample_away']}V vs "
                        f"{away_stats['sample_home']}D/{away_stats['sample_away']}V): "
                        f"{probs['home_exp_goals']} — {probs['away_exp_goals']} "
                        f"· P(1)={probs['h']:.0f}% P(X)={probs['d']:.0f}% P(2)={probs['a']:.0f}% "
                        f"· P(Nad 2.5)={probs['over']:.0f}% P(Pod 2.5)={probs['under']:.0f}%"
                    )
            if m["odds"]:
                st.caption("1X2:")
                for bm_name, odds in zip(m["bookmakers"], m["odds"]):
                    st.write(f"**{bm_name}**: 1 = {odds['h']:.2f} · X = {odds['d']:.2f} · 2 = {odds['a']:.2f}")
            if m.get("totals_odds"):
                st.caption("Nad/Pod 2.5 gólu:")
                for bm_name, odds in zip(m["totals_bookmakers"], m["totals_odds"]):
                    st.write(f"**{bm_name}**: Nad = {odds['over']:.2f} · Pod = {odds['under']:.2f}")
            if not m["odds"] and not m.get("totals_odds"):
                st.write("Žiadne kurzy k dispozícii.")

with tab_history:
    bank_history = db.get_bankroll_history()
    if bank_history:
        chart_data = {row["timestamp"][:16].replace("T", " "): row["bank"] for row in bank_history}
        st.line_chart(chart_data)

    st.caption(f"Aktuálny bank: **€{db.get_current_bank():.2f}**")

    open_tips = db.list_open_tips()
    if open_tips:
        st.markdown("**Otvorené tipy — vysporiadaj, keď je výsledok známy:**")
        for tip in open_tips:
            with st.container(border=True):
                st.write(f"**{tip['match']}** — {tip['outcome']} ({tip['market']}) @ {tip['odds']:.2f} · €{tip['stake']:.2f}")
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("✅ Vyhral", key=f"win_{tip['id']}"):
                        db.settle_tip(tip["id"], won=True)
                        st.rerun()
                with col2:
                    if st.button("❌ Prehral", key=f"lose_{tip['id']}"):
                        db.settle_tip(tip["id"], won=False)
                        st.rerun()
    else:
        st.caption("Žiadne otvorené tipy. Zaznamenaj si tip v záložke Zápasy, nech sa tu objaví.")

    settled = [t for t in db.list_all_tips() if t["status"] == "settled"]
    if settled:
        with st.expander(f"📋 História vysporiadaných tipov ({len(settled)})"):
            st.dataframe(
                [{"zápas": t["match"], "výsledok": t["outcome"], "kurz": t["odds"], "stávka": t["stake"],
                  "výsledok tipu": "✅ výhra" if t["result"] == "won" else "❌ prehra",
                  "zisk/strata": t["profit"], "dátum": t["settled_at"][:16].replace("T", " ") if t["settled_at"] else ""}
                 for t in settled],
                use_container_width=True, hide_index=True,
            )
