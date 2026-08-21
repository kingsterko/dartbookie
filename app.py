"""
EDGE XI - Premier League value betting dashboard (Faza 1)
Spustenie lokalne: streamlit run app.py
Nasadenie: Streamlit Community Cloud (viz README.md)
"""

import streamlit as st
from datetime import datetime

from odds_client import fetch_epl_odds
from model import analyze_match, analyze_match_with_model
from api_football_client import get_team_stats_by_name, ApiFootballError
from poisson_model import predict_match

st.set_page_config(page_title="EDGE XI", page_icon="⚽", layout="centered")

# ---------- Ziskaj API kluce (zo secrets alebo rucne zadane) ----------
default_odds_key = st.secrets.get("ODDS_API_KEY", "") if hasattr(st, "secrets") else ""
default_football_key = st.secrets.get("FOOTBALL_API_KEY", "") if hasattr(st, "secrets") else ""

st.markdown(
    "<h1 style='margin-bottom:0'>EDGE<span style='color:#3DFF7A'>XI</span></h1>"
    "<p style='color:#8A9088;margin-top:0'>Premier League &middot; value betting dashboard</p>",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Nastavenia")
    api_key = st.text_input("The Odds API kľúč", value=default_odds_key, type="password")
    football_key = st.text_input("API-Football kľúč (voliteľné)", value=default_football_key, type="password")
    use_own_model = st.checkbox(
        "Použiť vlastný xG/Poisson model",
        value=bool(football_key),
        help="Vyžaduje API-Football kľúč. Bez neho appka porovnáva len bookmakerov medzi sebou.",
    )
    season = st.number_input("Sezóna (API-Football)", min_value=2020, max_value=2030, value=2026)
    if use_own_model:
        model_match_limit = st.slider(
            "Počet najbližších zápasov pre vlastný model", min_value=1, max_value=12, value=4,
            help="Free plán API-Football má nízky limit requestov/minútu. Menej zápasov = rýchlejšie a spoľahlivejšie.",
        )
    else:
        model_match_limit = 0
    bank = st.number_input("Aktuálny bank (€)", min_value=0.0, value=10.0, step=0.5)
    st.caption(
        "Bank sa zatiaľ neukladá medzi reštartami appky (Fáza 1). "
        "Databázu na históriu tipov pridáme v ďalšom kroku."
    )
    st.divider()
    if use_own_model:
        st.caption(
            "Fáza 2: vlastný Poissonov model z priemerných golov tímov (API-Football), "
            "porovnaný s trhom. Pri vyšších kurzoch sa odhad modelu automaticky "
            "'stiahne' bližšie k trhovej cene (menšia dôvera)."
        )
    else:
        st.caption(
            "Fáza 1: porovnáva kurzy naprieč bookmakermi bez vlastného modelu. "
            "Zapni 'vlastný model' vyššie pre presnejšiu analýzu."
        )

if not api_key:
    st.info("Zadaj svoj The Odds API kľúč v ľavom paneli, aby appka mohla stiahnuť aktuálne kurzy.")
    st.stop()


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def cached_team_stats(_football_key: str, team_name: str, season: int):
    return get_team_stats_by_name(_football_key, team_name, season)


if st.button("🔄 Načítať najbližšie zápasy a kurzy", type="primary"):
    st.session_state["refresh"] = True

if "refresh" not in st.session_state:
    st.session_state["refresh"] = True  # nacitaj aj pri prvom otvoreni

if st.session_state.get("refresh"):
    with st.spinner("Sťahujem kurzy z The Odds API..."):
        try:
            matches = fetch_epl_odds(api_key)
            st.session_state["matches"] = matches
            st.session_state["refresh"] = False
        except Exception as e:
            st.error(f"Nepodarilo sa stiahnuť dáta: {e}")
            st.stop()

matches = st.session_state.get("matches", [])

if not matches:
    st.warning("Žiadne nadchádzajúce zápasy sa nenašli (alebo API vrátilo prázdny výsledok).")
    st.stop()

st.caption(f"Nájdených {len(matches)} zápasov · aktualizované {datetime.now().strftime('%H:%M')}")

all_tips = []
model_warnings = []

for i, m in enumerate(matches):
    if len(m["odds"]) < 3:
        continue

    tips = None
    if use_own_model and football_key and i < model_match_limit:
        with st.spinner(f"Počítam xG model pre {m['home']} vs {m['away']}..."):
            try:
                home_stats = cached_team_stats(football_key, m["home"], season)
                away_stats = cached_team_stats(football_key, m["away"], season)
            except ApiFootballError as e:
                home_stats = away_stats = None
                model_warnings.append(f"{m['home']} vs {m['away']}: {e}")
        if home_stats and away_stats:
            own_probs = predict_match(home_stats, away_stats)
            tips = analyze_match_with_model(
                m["home"], m["away"], own_probs, m["odds"], m["bookmakers"], bank
            )
        elif not model_warnings or m["home"] not in model_warnings[-1]:
            model_warnings.append(f"{m['home']} vs {m['away']}: štatistiky tímu sa nenašli, použil sa fallback.")

    if tips is None:
        tips = analyze_match(m["home"], m["away"], m["odds"], m["bookmakers"], bank)

    all_tips.extend(tips)

if model_warnings:
    with st.expander(f"⚠️ {len(model_warnings)} zápas(y) bez vlastného modelu (fallback na cross-bookmaker)"):
        for w in model_warnings:
            st.caption(w)

st.subheader("💡 Value tipy")
if not all_tips:
    st.write("Momentálne žiadny zápas neprešiel prahom pre value tip. To je v poriadku — "
             "znamená to, že trh je efektívne ocenený a appka správne nič neodporúča.")
else:
    for t in sorted(all_tips, key=lambda x: -x.edge):
        with st.container(border=True):
            col1, col2 = st.columns([3, 1])
            with col1:
                st.markdown(f"**{t.match}**")
                st.caption(f"{t.outcome} @ {t.bookmaker} · kurz {t.odds:.2f}")
            with col2:
                st.metric("Edge", f"+{t.edge:.1f}%", delta=f"prah {t.threshold:.1f}%")
            st.write(f"Odporúčaná stávka: **€{t.stake:.2f}** ({t.stake / bank * 100:.1f}% banku)")

st.divider()
st.subheader("📋 Všetky zápasy a kurzy")
for m in matches:
    with st.expander(f"{m['home']} vs {m['away']} — {m['commence_time'][:16].replace('T', ' ')}"):
        if use_own_model and football_key:
            try:
                home_stats = cached_team_stats(football_key, m["home"], season)
                away_stats = cached_team_stats(football_key, m["away"], season)
            except ApiFootballError:
                home_stats = away_stats = None
            if home_stats and away_stats:
                probs = predict_match(home_stats, away_stats)
                st.caption(
                    f"xG model: {probs['home_exp_goals']} — {probs['away_exp_goals']} "
                    f"· P(1)={probs['h']:.0f}% P(X)={probs['d']:.0f}% P(2)={probs['a']:.0f}%"
                )
        if not m["odds"]:
            st.write("Žiadne kurzy k dispozícii.")
            continue
        for bm_name, odds in zip(m["bookmakers"], m["odds"]):
            st.write(f"**{bm_name}**: 1 = {odds['h']:.2f} · X = {odds['d']:.2f} · 2 = {odds['a']:.2f}")
