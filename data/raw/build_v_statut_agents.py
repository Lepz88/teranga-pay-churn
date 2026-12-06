import numpy as np
import pandas as pd

REF_DATE = pd.Timestamp("2026-09-30")
START_DATE = pd.Timestamp("2025-10-01")

# 1. Chargement des fichiers
agents = pd.read_csv("agents.csv", parse_dates=["date_recrutement"])
ruptures = pd.read_csv("ruptures_liquidite.csv")
tx = pd.read_csv("transactions.csv")
tx = tx.drop_duplicates(subset=["id_transaction"])
tx = tx[tx["montant_fcfa"].notna() & (tx["montant_fcfa"] > 0)]

# Normalisation de la date de transaction
date_col = "date_jour" if "date_jour" in tx.columns else "date_heure"
tx["date_jour"] = pd.to_datetime(tx[date_col]).dt.normalize()

# Garder uniquement les transactions réussies (et dédoublonner si besoin)
tx_ok = tx[tx["statut"] == "Reussie"].drop_duplicates()

# 2. Dernière activité + volumes
agg_tx = tx_ok.groupby("id_agent").agg(
    derniere_transaction=("date_jour", "max"),
    volume_total=("montant_fcfa", "sum"),
    commissions_totales=("commission_agent_fcfa", "sum"),
).reset_index()

# 3. Ruptures par agent
agg_rup = ruptures.groupby("id_agent").size().reset_index(name="nb_ruptures")

# 4. Signal d'alerte (30 derniers jours vs moyenne des 3 mois précédents)
tx_signal = tx_ok.merge(agents[["id_agent", "date_recrutement"]], on="id_agent")
tx_signal = tx_signal[tx_signal["date_recrutement"] <= REF_DATE - pd.Timedelta(days=120)]

sig = tx_signal.groupby("id_agent").agg(
    derniere_tx=("date_jour", "max"),
    tx_30j=("date_jour", lambda s: (s > REF_DATE - pd.Timedelta(days=30)).sum()),
    tx_90j_prec=("date_jour", lambda s: ((s > REF_DATE - pd.Timedelta(days=120)) & (s <= REF_DATE - pd.Timedelta(days=30))).sum()),
).reset_index()

sig = sig[sig["derniere_tx"] > REF_DATE - pd.Timedelta(days=14)].copy()
sig["tx_mois_hab"] = sig["tx_90j_prec"] / 3.0
sig["activite_vs_habitude_pct"] = np.where(
    sig["tx_mois_hab"] > 0,
    np.round(100.0 * sig["tx_30j"] / sig["tx_mois_hab"]),
    np.nan,
)


# 5. Assemblage final (identique à 08b_vue_dashboard.sql)
df = (
    agents.merge(agg_tx, on="id_agent", how="left")
          .merge(agg_rup, on="id_agent", how="left")
          .merge(sig[["id_agent", "activite_vs_habitude_pct"]], on="id_agent", how="left")
)

df["jours_inactivite"] = (REF_DATE - df["derniere_transaction"]).dt.days

df["statut"] = np.select(
    [
        df["derniere_transaction"].isna(),
        df["jours_inactivite"] <= 14,
        df["jours_inactivite"] <= 30,
    ],
    ["4. Jamais activé", "1. Actif", "2. À risque"],
    default="3. Churn",
)

debut_obs = df["date_recrutement"].clip(lower=START_DATE)
df["mois_actifs"] = ((df["derniere_transaction"] - debut_obs).dt.days / 30.4).clip(lower=1.0)

df["volume_mensuel_fcfa"] = np.round(df["volume_total"] / df["mois_actifs"])
df["commissions_mensuelles_fcfa"] = np.round(df["commissions_totales"] / df["mois_actifs"])

est_active = df["statut"] != "4. Jamais activé"
df["nb_ruptures"] = np.where(est_active, df["nb_ruptures"].fillna(0), np.nan)
df["ruptures_par_mois"] = np.where(est_active, np.round(df["nb_ruptures"] / df["mois_actifs"], 2), np.nan)

rpm = df["nb_ruptures"] / df["mois_actifs"]
df["classe_ruptures"] = np.select(
    [~est_active, rpm < 0.5, rpm < 1.0, rpm < 2.0],
    [None, "1. Moins de 0,5", "2. De 0,5 à 1", "3. De 1 à 2"],
    default="4. 2 ou plus",
)

df["priorite_appel"] = np.select(
    [df["activite_vs_habitude_pct"] < 50, df["activite_vs_habitude_pct"] < 80],
    ["1. Appeler cette semaine", "2. Surveiller"],
    default=None,
)

# Vérification rapide dans le terminal
print(df.groupby("statut").agg(
    nb_agents=("id_agent", "count"),
    volume_mfcfa=("volume_mensuel_fcfa", lambda s: round(s.sum() / 1e6, 1)),
    a_appeler=("priorite_appel", lambda s: (s == "1. Appeler cette semaine").sum()),
    a_surveiller=("priorite_appel", lambda s: (s == "2. Surveiller").sum()),
))

df.to_csv("v_statut_agents.csv", index=False)
print("\n✅ Fichier v_statut_agents.csv généré avec succès !")