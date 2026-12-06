from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

# --- Configuration de la page ---
st.set_page_config(
    page_title="Teranga Pay — Pilotage du Churn Agents",
    page_icon="📱",
    layout="wide",
)

# --- Chargement des données ---
@st.cache_data
def load_data():
    candidates = [
        Path("data/raw/v_statut_agents.csv"),
        Path("v_statut_agents.csv"),
    ]
    csv_path = next((p for p in candidates if p.exists()), None)
    if csv_path is None:
        st.error("Fichier `v_statut_agents.csv` introuvable. Placez-le dans `data/raw/` ou à côté de `app.py`.")
        st.stop()

    df = pd.read_csv(csv_path)
    for col in ["date_recrutement", "derniere_transaction"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    mapping_regions = {
        "dakar": "Dakar",
        "diourbel": "Diourbel",
        "fatick": "Fatick",
        "kaffrine": "Kaffrine",
        "kaolack": "Kaolack",
        "kedougou": "Kédougou",
        "kédougou": "Kédougou",
        "kolda": "Kolda",
        "louga": "Louga",
        "matam": "Matam",
        "saint-louis": "Saint-Louis",
        "saint louis": "Saint-Louis",
        "st louis": "Saint-Louis",
        "st-louis": "Saint-Louis",
        "sedhiou": "Sédhiou",
        "sédhiou": "Sédhiou",
        "tambacounda": "Tambacounda",
        "thies": "Thiès",
        "thiès": "Thiès",
        "ziguinchor": "Ziguinchor",
    }
    df["region"] = (
        df["region"]
        .astype(str)
        .str.strip()
        .str.lower()
        .map(mapping_regions)
        .fillna(df["region"].astype(str).str.strip())
    )
    return df

df_raw = load_data()

# --- Barre latérale : Filtres ---
st.sidebar.title("📱 Teranga Pay")
st.sidebar.caption("Analyse du churn réseau d'agents — Réf. 30/09/2026")
st.sidebar.divider()

regions = sorted(df_raw["region"].dropna().unique())
sel_regions = st.sidebar.multiselect("Région", regions, default=regions)

milieux = sorted(df_raw["milieu"].dropna().unique())
sel_milieux = st.sidebar.multiselect("Milieu", milieux, default=milieux)

types_pt = sorted(df_raw["type_point"].dropna().unique())
sel_types = st.sidebar.multiselect("Type de point", types_pt, default=types_pt)

df = df_raw[
    df_raw["region"].isin(sel_regions)
    & df_raw["milieu"].isin(sel_milieux)
    & df_raw["type_point"].isin(sel_types)
].copy()

# Agents activés (hors "4. Jamais activé") pour le calcul du taux de churn
df_actifs_ou_churn = df[df["statut"] != "4. Jamais activé"]
nb_actives = len(df_actifs_ou_churn)
nb_actifs = (df["statut"] == "1. Actif").sum()
nb_risque = (df["statut"] == "2. À risque").sum()
nb_churn = (df["statut"] == "3. Churn").sum()
taux_churn = (nb_churn / nb_actives * 100) if nb_actives > 0 else 0.0
vol_perdu_m = df.loc[df["statut"] == "3. Churn", "volume_mensuel_fcfa"].sum() / 1e6

# --- En-tête ---
st.title("📱 Teranga Pay — Dashboard Churn des Agents")
st.caption("Synchronisé avec la vue SQL `analytics.v_statut_agents` (PostgreSQL / Power BI)")

# --- Onglets ---
tab1, tab2, tab3 = st.tabs([
    "📊 Vue Executive",
    "💧 Causes & Ruptures de liquidité",
    "📞 Plan d'action (Agents à appeler)",
])

# ==============================================================================
# ONGLET 1 : VUE EXECUTIVE
# ==============================================================================
with tab1:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Taux de Churn", f"{taux_churn:.1f} %", help="Churnés / Agents activés")
    c2.metric("Agents Churnés", f"{nb_churn:,}".replace(",", " "))
    c3.metric("Volume perdu / mois", f"{vol_perdu_m:.1f} M FCFA")
    c4.metric("Agents Actifs", f"{nb_actifs:,}".replace(",", " "))
    c5.metric("Agents À risque", f"{nb_risque:,}".replace(",", " "))

    st.divider()

    col_left, col_right = st.columns(2)

    # 1. Churn par milieu (Rural vs Urbain)
    with col_left:
        st.subheader("Taux de churn par milieu")
        mil_df = (
            df_actifs_ou_churn.groupby("milieu", as_index=False)
            .agg(
                actives=("id_agent", "count"),
                churns=("statut", lambda s: (s == "3. Churn").sum()),
            )
        )
        mil_df["taux_churn_pct"] = (
            mil_df["churns"].astype(float) / mil_df["actives"].astype(float) * 100
        ).round(1)
        fig_mil = px.bar(
            mil_df,
            x="milieu",
            y="taux_churn_pct",
            text="taux_churn_pct",
            color="milieu",
            labels={"milieu": "Milieu", "taux_churn_pct": "Taux de churn (%)"},
            color_discrete_sequence=["#E74C3C", "#2E86C1"],
        )
        fig_mil.update_traces(texttemplate="%{text:.1f} %", textposition="outside")
        fig_mil.update_layout(showlegend=False, yaxis_range=[0, max(mil_df["taux_churn_pct"].max() * 1.2, 10)])
        st.plotly_chart(fig_mil, use_container_width=True)

    # 2. Répartition des statuts
    with col_right:
        st.subheader("Répartition du parc d'agents")
        stat_df = df["statut"].value_counts().reset_index()
        stat_df.columns = ["statut", "nb_agents"]
        stat_df = stat_df.sort_values("statut")
        fig_stat = px.pie(
            stat_df,
            names="statut",
            values="nb_agents",
            hole=0.45,
            color="statut",
            color_discrete_map={
                "1. Actif": "#27AE60",
                "2. À risque": "#F39C12",
                "3. Churn": "#E74C3C",
                "4. Jamais activé": "#95A5A6",
            },
        )
        st.plotly_chart(fig_stat, use_container_width=True)

    # 3. Taux de churn par région
    st.subheader("Taux de churn par région")
    reg_df = (
        df_actifs_ou_churn.groupby("region", as_index=False)
        .agg(
            actives=("id_agent", "count"),
            churns=("statut", lambda s: (s == "3. Churn").sum()),
            vol_perdu_m=("volume_mensuel_fcfa", lambda s: s[df_actifs_ou_churn.loc[s.index, "statut"] == "3. Churn"].sum() / 1e6),
        )
    )
    reg_df["taux_churn_pct"] = (
        reg_df["churns"].astype(float) / reg_df["actives"].astype(float) * 100
    ).round(1)
    reg_df = reg_df.sort_values("taux_churn_pct", ascending=True)

    fig_reg = px.bar(
        reg_df,
        x="taux_churn_pct",
        y="region",
        orientation="h",
        text="taux_churn_pct",
        color="taux_churn_pct",
        color_continuous_scale="Reds",
        labels={"taux_churn_pct": "Taux de churn (%)", "region": "Région"},
    )
    fig_reg.update_traces(texttemplate="%{text:.1f} %", textposition="outside")
    fig_reg.update_layout(coloraxis_showscale=False, height=450)
    st.plotly_chart(fig_reg, use_container_width=True)

# ==============================================================================
# ONGLET 2 : CAUSES & RUPTURES DE LIQUIDITÉ
# ==============================================================================
with tab2:
    st.subheader("Impact des ruptures de cash mensuelles sur le churn")

    rup_df = (
        df_actifs_ou_churn.dropna(subset=["classe_ruptures"])
        .groupby("classe_ruptures", as_index=False)
        .agg(
            actives=("id_agent", "count"),
            churns=("statut", lambda s: (s == "3. Churn").sum()),
            vol_perdu_m=("volume_mensuel_fcfa", lambda s: s[df_actifs_ou_churn.loc[s.index, "statut"] == "3. Churn"].sum() / 1e6),
        )
        .sort_values("classe_ruptures")
    )
    rup_df["taux_churn_pct"] = (
        rup_df["churns"].astype(float) / rup_df["actives"].astype(float) * 100
    ).round(1)

    c_l, c_r = st.columns(2)
    with c_l:
        fig_rup = px.bar(
            rup_df,
            x="classe_ruptures",
            y="taux_churn_pct",
            text="taux_churn_pct",
            color="taux_churn_pct",
            color_continuous_scale="OrRd",
            labels={"classe_ruptures": "Ruptures / mois", "taux_churn_pct": "Taux de churn (%)"},
            title="Taux de churn par fréquence de ruptures",
        )
        fig_rup.update_traces(texttemplate="%{text:.1f} %", textposition="outside")
        fig_rup.update_layout(coloraxis_showscale=False, yaxis_range=[0, max(rup_df["taux_churn_pct"].max() * 1.2, 10)])
        st.plotly_chart(fig_rup, use_container_width=True)

    with c_r:
        fig_vol = px.bar(
            rup_df,
            x="classe_ruptures",
            y="vol_perdu_m",
            text="vol_perdu_m",
            color_discrete_sequence=["#C0392B"],
            labels={"classe_ruptures": "Ruptures / mois", "vol_perdu_m": "Volume perdu (M FCFA/mois)"},
            title="Volume mensuel perdu par classe de ruptures",
        )
        fig_vol.update_traces(texttemplate="%{text:.1f} M", textposition="outside")
        st.plotly_chart(fig_vol, use_container_width=True)

    st.dataframe(
        rup_df.rename(columns={
            "classe_ruptures": "Classe de ruptures / mois",
            "actives": "Agents activés",
            "churns": "Agents churnés",
            "taux_churn_pct": "Taux de churn (%)",
            "vol_perdu_m": "Volume perdu (M FCFA)",
        }),
        use_container_width=True,
        hide_index=True,
    )

# ==============================================================================
# ONGLET 3 : PLAN D'ACTION (AGENTS À APPELER)
# ==============================================================================
with tab3:
    action_df = df[df["priorite_appel"].notna()].copy()
    nb_appeler = (action_df["priorite_appel"] == "1. Appeler cette semaine").sum()
    nb_surveiller = (action_df["priorite_appel"] == "2. Surveiller").sum()
    vol_a_proteger = action_df["volume_mensuel_fcfa"].sum() / 1e6

    k1, k2, k3 = st.columns(3)
    k1.metric("🔴 À appeler cette semaine (< 50 %)", f"{nb_appeler}")
    k2.metric("🟠 À surveiller (50 % – 80 %)", f"{nb_surveiller}")
    k3.metric("💰 Volume mensuel à protéger", f"{vol_a_proteger:.1f} M FCFA")

    st.divider()

    priorites = sorted(action_df["priorite_appel"].unique())
    sel_prio = st.multiselect("Filtrer par priorité", priorites, default=priorites)
    filtered_action = action_df[action_df["priorite_appel"].isin(sel_prio)].sort_values(
        by=["priorite_appel", "volume_mensuel_fcfa"], ascending=[True, False]
    )

    cols_affichage = [
        "code_agent",
        "priorite_appel",
        "region",
        "milieu",
        "type_point",
        "activite_vs_habitude_pct",
        "volume_mensuel_fcfa",
        "ruptures_par_mois",
        "jours_inactivite",
    ]
    st.dataframe(
        filtered_action[cols_affichage].rename(columns={
            "code_agent": "Code Agent",
            "priorite_appel": "Priorité",
            "region": "Région",
            "milieu": "Milieu",
            "type_point": "Type de point",
            "activite_vs_habitude_pct": "Activité vs habitude (%)",
            "volume_mensuel_fcfa": "Volume mensuel (FCFA)",
            "ruptures_par_mois": "Ruptures / mois",
            "jours_inactivite": "Jours inactivité",
        }),
        use_container_width=True,
        hide_index=True,
    )

    csv_export = filtered_action[cols_affichage].to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="⬇️ Télécharger la liste d'appels (CSV)",
        data=csv_export,
        file_name="teranga_pay_agents_a_appeler.csv",
        mime="text/csv",
    )