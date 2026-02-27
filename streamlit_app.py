import os
import re
import math
import datetime as dt

import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

# =========================
# CONFIG
# =========================
st.set_page_config(page_title="Digital Twin Assessment", layout="wide")
st.title("Digital Twin Assessment Dashboard")

DB_PATH = "data/DT_Assessment_DB_Definizioni.xlsx"
READINESS_MAP = {"Assente": 0, "Basso": 1, "Medio": 2, "Alto": 3}

def map_target_to_numeric(x):
    if pd.isna(x):
        return np.nan
    s = str(x).strip()
    s = re.sub(r"\s+", " ", s).title()
    return READINESS_MAP.get(s, np.nan)

@st.cache_data
def load_db(db_path: str):
    xls = pd.ExcelFile(db_path)
    dt_levels = pd.read_excel(xls, "DT_LEVELS")
    dt_drivers_long = pd.read_excel(xls, "DT_DRIVERS_LONG")
    readiness_drivers_long = pd.read_excel(xls, "READINESS_DRIVERS_LONG")
    readiness_targets_long = pd.read_excel(xls, "READINESS_TARGETS_LONG")
    return dt_levels, dt_drivers_long, readiness_drivers_long, readiness_targets_long

def ensure_session_defaults():
    st.session_state.setdefault("meta_company", "")
    st.session_state.setdefault("meta_assessor", "")
    st.session_state.setdefault("meta_notes", "")

    st.session_state.setdefault("dt_driver_choice_df", None)
    st.session_state.setdefault("dt_cat_scores_df", None)
    st.session_state.setdefault("dt_score_dt", None)
    st.session_state.setdefault("dt_target", None)

    st.session_state.setdefault("readiness_records_df", None)
    st.session_state.setdefault("readiness_cat_df", None)
    st.session_state.setdefault("readiness_avg", None)

ensure_session_defaults()

if not os.path.exists(DB_PATH):
    st.error(f"DB non trovato: {DB_PATH}. Metti il file nella cartella data/.")
    st.stop()

dt_levels, dt_drivers_long, readiness_drivers_long, readiness_targets_long = load_db(DB_PATH)

# =========================
# SIDEBAR NAV
# =========================
page = st.sidebar.radio(
    "Navigazione",
    ["1 — DT Target", "2 — Readiness", "3 — Risultati"],
    index=0
)

with st.sidebar.expander("Info assessment (facoltative)", expanded=False):
    st.session_state["meta_company"] = st.text_input("Azienda / Progetto", value=st.session_state["meta_company"])
    st.session_state["meta_assessor"] = st.text_input("Compilato da", value=st.session_state["meta_assessor"])
    st.session_state["meta_notes"] = st.text_area("Note", value=st.session_state["meta_notes"])

# =========================
# PAGE 1 — DT TARGET
# =========================
if page == "1 — DT Target":
    st.header("1 — Valutazione livello DT Target (maturità richiesta)")

    st.caption("Regola: per ogni categoria il punteggio è il MAX dei driver. DT Target = ceil(media dei punteggi di categoria).")

    categories = sorted(dt_drivers_long["Categoria"].dropna().unique().tolist())

    driver_choice = []
    cat_scores = {}

    for cat in categories:
        st.subheader(f"Categoria: {cat}")
        df_cat = dt_drivers_long[dt_drivers_long["Categoria"] == cat].copy()
        drivers = df_cat["Driver"].dropna().unique().tolist()

        scores_this_cat = []

        for drv in drivers:
            df_drv = df_cat[df_cat["Driver"] == drv].sort_values("DT_Level")
            options = df_drv["DT_Level"].tolist()
            labels = df_drv["Descrizione_Livello"].fillna("").tolist()

            def fmt(level):
                idx = options.index(level)
                return f"DT-{level}: {labels[idx]}"

            default_idx = 0
            # prova a ripristinare scelta precedente se esiste
            prev = st.session_state.get("dt_driver_choice_df")
            if isinstance(prev, pd.DataFrame) and not prev.empty:
                m = prev[(prev["Categoria"] == cat) & (prev["Driver"] == drv)]
                if not m.empty:
                    prev_level = int(m.iloc[0]["DT_Level_Scelto"])
                    if prev_level in options:
                        default_idx = options.index(prev_level)

            sel = st.radio(
                drv,
                options=options,
                index=default_idx,
                format_func=fmt,
                key=f"DT_{cat}_{drv}"
            )

            driver_choice.append({"Categoria": cat, "Driver": drv, "DT_Level_Scelto": int(sel)})
            scores_this_cat.append(int(sel))

        cat_scores[cat] = max(scores_this_cat) if scores_this_cat else np.nan

    df_driver_choice = pd.DataFrame(driver_choice)
    df_cat = pd.DataFrame({"Categoria": list(cat_scores.keys()), "Score_Categoria": list(cat_scores.values())})
    score_dt = float(df_cat["Score_Categoria"].mean())
    dt_target = int(math.ceil(score_dt)) if not np.isnan(score_dt) else None

    # Save to session
    st.session_state["dt_driver_choice_df"] = df_driver_choice
    st.session_state["dt_cat_scores_df"] = df_cat
    st.session_state["dt_score_dt"] = score_dt
    st.session_state["dt_target"] = dt_target

    st.divider()
    c1, c2 = st.columns(2)
    c1.metric("Score medio (categorie)", "-" if dt_target is None else round(score_dt, 2))
    c2.metric("DT Target", "-" if dt_target is None else f"DT-{dt_target}")

    if dt_target is not None and "Livello" in dt_levels.columns:
        row = dt_levels[dt_levels["Livello"] == dt_target]
        if not row.empty:
            nome = row.iloc[0].get("Nome", "")
            descr = row.iloc[0].get("Descrizione", "")
            if isinstance(nome, str) and nome.strip():
                st.write(f"**{nome}**")
            if isinstance(descr, str) and descr.strip():
                st.info(descr)

    fig_bar = px.bar(
        df_cat, x="Categoria", y="Score_Categoria",
        range_y=[0, 5],
        title="Score DT per Categoria (MAX dei driver)"
    )
    st.plotly_chart(fig_bar, use_container_width=True)

    with st.expander("Dettaglio scelte (driver DT)", expanded=False):
        st.dataframe(df_driver_choice, use_container_width=True)

# =========================
# PAGE 2 — READINESS
# =========================
elif page == "2 — Readiness":
    st.header("2 — Valutazione Readiness Aziendale (stato attuale)")

    r_categories = sorted(readiness_drivers_long["Categoria"].dropna().unique().tolist())

    readiness_records = []
    readiness_cat = {}

    for cat in r_categories:
        st.subheader(f"Categoria: {cat}")
        df_cat_r = readiness_drivers_long[readiness_drivers_long["Categoria"] == cat].copy()
        drivers = df_cat_r["Driver"].dropna().unique().tolist()

        vals = []
        for drv in drivers:
            df_drv = df_cat_r[df_cat_r["Driver"] == drv].copy()
            order = ["Assente", "Basso", "Medio", "Alto"]
            df_drv["Readiness_Level"] = pd.Categorical(df_drv["Readiness_Level"], categories=order, ordered=True)
            df_drv = df_drv.sort_values("Readiness_Level")

            levels = df_drv["Readiness_Level"].tolist()
            descs = df_drv["Descrizione_Livello"].fillna("").tolist()

            def fmt(level):
                idx = levels.index(level)
                return f"{level}: {descs[idx]}"

            default_idx = 0
            # ripristina scelta precedente se esiste
            prev = st.session_state.get("readiness_records_df")
            if isinstance(prev, pd.DataFrame) and not prev.empty:
                m = prev[(prev["Categoria"] == cat) & (prev["Driver"] == drv)]
                if not m.empty:
                    prev_level = str(m.iloc[0]["Readiness_Level"])
                    if prev_level in levels:
                        default_idx = levels.index(prev_level)

            sel = st.radio(
                drv,
                options=levels,
                index=default_idx,
                format_func=fmt,
                key=f"R_{cat}_{drv}"
            )
            score = READINESS_MAP.get(sel, np.nan)

            readiness_records.append({
                "Categoria": cat,
                "Driver": drv,
                "Readiness_Level": sel,
                "Readiness_Score": float(score)
            })
            vals.append(float(score))

        readiness_cat[cat] = float(np.mean(vals)) if len(vals) else np.nan

    df_readiness = pd.DataFrame(readiness_records)
    df_read_cat = pd.DataFrame({"Categoria": list(readiness_cat.keys()), "Readiness_Attuale": list(readiness_cat.values())})
    readiness_avg = float(df_read_cat["Readiness_Attuale"].mean())

    # Save to session
    st.session_state["readiness_records_df"] = df_readiness
    st.session_state["readiness_cat_df"] = df_read_cat
    st.session_state["readiness_avg"] = readiness_avg

    st.divider()
    st.metric("Readiness media (categorie)", round(readiness_avg, 2) if not np.isnan(readiness_avg) else "-")

    fig_bar = px.bar(
        df_read_cat, x="Categoria", y="Readiness_Attuale",
        range_y=[0, 3],
        title="Readiness per Categoria (media dei driver)"
    )
    st.plotly_chart(fig_bar, use_container_width=True)

    with st.expander("Dettaglio scelte (driver readiness)", expanded=False):
        st.dataframe(df_readiness, use_container_width=True)

# =========================
# PAGE 3 — RESULTS
# =========================
else:
    st.header("3 — Risultati (DT Target + Readiness + Gap)")

    dt_target = st.session_state.get("dt_target")
    score_dt = st.session_state.get("dt_score_dt")
    df_cat = st.session_state.get("dt_cat_scores_df")
    df_driver_choice = st.session_state.get("dt_driver_choice_df")

    df_read_cat = st.session_state.get("readiness_cat_df")
    readiness_avg = st.session_state.get("readiness_avg")
    df_readiness = st.session_state.get("readiness_records_df")

    if dt_target is None or df_cat is None or df_driver_choice is None:
        st.warning("Compila prima la pagina 1 — DT Target.")
        st.stop()

    if df_read_cat is None or df_readiness is None:
        st.warning("Compila prima la pagina 2 — Readiness.")
        st.stop()

    # KPI
    c1, c2, c3 = st.columns(3)
    c1.metric("DT Target", f"DT-{dt_target}")
    c2.metric("Score DT (media categorie)", round(float(score_dt), 2))
    c3.metric("Readiness media", round(float(readiness_avg), 2) if not np.isnan(readiness_avg) else "-")

    # Target readiness richiesto per DT
    targ = readiness_targets_long[readiness_targets_long["DT_Level"] == int(dt_target)].copy()
    targ["Readiness_Target"] = targ["Min_Readiness_Qual"].apply(map_target_to_numeric)

    df_gap = df_read_cat.merge(
        targ[["Categoria", "Min_Readiness_Qual", "Readiness_Target"]],
        on="Categoria",
        how="left"
    ).rename(columns={"Min_Readiness_Qual": "Target_Qual"})

    df_gap["Gap"] = df_gap["Readiness_Target"] - df_gap["Readiness_Attuale"]
    gap_avg = float(df_gap["Gap"].mean())

    st.metric("Gap medio (Target - Attuale)", round(gap_avg, 2) if not np.isnan(gap_avg) else "-")

    # Radar
    radar = df_gap.dropna(subset=["Readiness_Attuale", "Readiness_Target"]).copy()
    fig_radar = go.Figure()
    fig_radar.add_trace(go.Scatterpolar(
        r=radar["Readiness_Attuale"], theta=radar["Categoria"],
        fill="toself", name="Attuale"
    ))
    fig_radar.add_trace(go.Scatterpolar(
        r=radar["Readiness_Target"], theta=radar["Categoria"],
        fill="toself", name="Target"
    ))
    fig_radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 3])),
        title="Radar Readiness — Attuale vs Target"
    )

    # Bar gap
    fig_gap = px.bar(
        df_gap.sort_values("Gap", ascending=False),
        x="Categoria", y="Gap",
        title="Gap per Categoria (Target - Attuale)"
    )

    colA, colB = st.columns(2)
    with colA:
        st.plotly_chart(fig_radar, use_container_width=True)
    with colB:
        st.plotly_chart(fig_gap, use_container_width=True)

    st.subheader("Tabella Gap")
    st.dataframe(df_gap, use_container_width=True)

    # Export
    st.subheader("Export")
    export_name = f"Risultati_Assessment_{dt.datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

    company = st.session_state.get("meta_company", "")
    assessor = st.session_state.get("meta_assessor", "")
    notes = st.session_state.get("meta_notes", "")

    with pd.ExcelWriter(export_name, engine="openpyxl") as w:
        pd.DataFrame([{
            "Azienda_Progetto": company,
            "Compilato_da": assessor,
            "Note": notes,
            "DT_Target": int(dt_target),
            "Score_DT": float(score_dt),
            "Readiness_Media": float(readiness_avg),
            "Gap_Medio": float(gap_avg),
        }]).to_excel(w, sheet_name="SUMMARY", index=False)

        df_driver_choice.to_excel(w, sheet_name="DT_DRIVER_CHOICES", index=False)
        df_cat.to_excel(w, sheet_name="DT_CATEGORY_SCORES", index=False)
        df_readiness.to_excel(w, sheet_name="READINESS_CHOICES", index=False)
        df_read_cat.to_excel(w, sheet_name="READINESS_CATEGORY", index=False)
        df_gap.to_excel(w, sheet_name="GAP", index=False)

    with open(export_name, "rb") as f:
        st.download_button("Scarica Excel risultati", f, file_name=export_name)