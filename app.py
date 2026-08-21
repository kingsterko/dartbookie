"""
EDGE XI - Premier League value betting dashboard (Faza 1)
Spustenie lokalne: streamlit run app.py
Nasadenie: Streamlit Community Cloud (viz README.md)
"""

import streamlit as st
from datetime import datetime

from odds_client import fetch_epl_odds
from model import analyze_match

st.set_page_config(page_title="EDGE XI", page_icon="⚽", layout="centered")

# ---------- Ziskaj API kluc (zo secrets alebo rucne zadany) ----------
default_key = st.secrets.get("ODDS_API_KEY", "") if hasattr(st, "secrets") else ""

st.markdown(
    "<h1 style='margin-bottom:0'>EDGE<span style='color:#3DFF7A'>XI</span></h1>"
    "<p style='color:#8A9088;margin-top:0'>Premier League &middot; cross-bookmaker value detection</p>",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Nastavenia")
    api_key = st.text_input("The Odds API kľúč", value=default_key, type="password")
    bank = st.number_input("Aktuálny bank (€)", min_value=0.0, value=10.0, step=0.5)
    st.caption(
        "Bank sa zatiaľ neukladá medzi reštartami appky (Fáza 1). "
        "Databázu na históriu tipov pridáme v ďalšom kroku."
    )
    st.divider()
    st.caption(
        "Stratégia: porovnáva kurzy naprieč bookmakermi. Ak jeden bookmaker "
        "platí citeľne viac než trhový konsenzus, appka to označí ako value. "
        "Prah edge rastie s kurzom, stávka = ¼ Kelly, min. €0.50."
    )

if not api_key:
    st.info("Zadaj svoj The Odds API kľúč v ľavom paneli, aby appka mohla stiahnuť aktuálne kurzy.")
    st.stop()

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
for m in matches:
    if len(m["odds"]) < 3:
        continue
    tips = analyze_match(m["home"], m["away"], m["odds"], m["bookmakers"], bank)
    all_tips.extend(tips)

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
        if not m["odds"]:
            st.write("Žiadne kurzy k dispozícii.")
            continue
        for bm_name, odds in zip(m["bookmakers"], m["odds"]):
            st.write(f"**{bm_name}**: 1 = {odds['h']:.2f} · X = {odds['d']:.2f} · 2 = {odds['a']:.2f}")
