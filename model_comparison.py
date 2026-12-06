from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
import statsmodels.api as sm
import statsmodels.formula.api as smf

BM_FORMULA = "recorded_claim_count ~ bm10"
BM_AGE_FORMULA = "recorded_claim_count ~ bm10 + C(age_group)"


def fit_frequency_model(data, formula):
    model = smf.glm(
        formula=formula,
        data=data,
        family=sm.families.Poisson(),
        offset=np.log(data["exposure"]),
    )
    return model.fit()

policies = pd.read_csv("fre_mtpl2_policies.csv", sep=",")
split = pd.read_csv("fre_mtpl2_split.csv", sep=",")

policies = pd.merge(policies, split, how= "left",on="idpol" , validate="many_to_one")

train = policies.loc[policies["split"] == "train"]
test = policies.loc[policies["split"] == "test"]

model_train = train.copy()
model_train["bm10"] = (model_train["bonusmalus"]-100)/10

result = fit_frequency_model(model_train, BM_FORMULA)
print("Poisson-Modell mit Bonus-Malus | Koeffizienten")
print(result.params.round(4).to_string())
print(f"Faktor für die erwartete Schadenrate je +10 Bonus-Malus-Punkte: {np.exp(result.params['bm10']):.3f}")


model_test = test.copy()
model_test["bm10"] = (model_test["bonusmalus"]-100)/10
model_test["bmgroup"] = np.sign(model_test["bm10"])

model_test["predicted_count"] = result.predict(model_test, offset=np.log(model_test["exposure"]))

print("\nSchadenanzahl im Testbestand | beobachtet und vom Bonus-Malus-Modell prognostiziert")
print("Bonus-Malus-Gruppen: -1 = unter 100, 0 = genau 100, 1 = über 100")
print(model_test.groupby("bmgroup")[["recorded_claim_count", "predicted_count"]].sum().round(2))

claims_per_year = model_train["recorded_claim_count"].sum() / model_train["exposure"].sum()
model_test["baseline_count"] = model_test["exposure"] * claims_per_year

model_train["age_group"] = pd.cut(model_train["drivage"],
                                  [18, 25, 35, 50, 65, np.inf],
                                  right = False,
                                  labels= ["18-24", "25-34", "35-49", "50-64", "65+"]   
                                  )


results = []
folds = sklearn.model_selection.KFold(n_splits=5, shuffle=True, random_state=42)

for fit_idx, val_idx in folds.split(model_train):
    fit_data = model_train.iloc[fit_idx]
    val_data = model_train.iloc[val_idx]

    result_bm = fit_frequency_model(fit_data, BM_FORMULA)
    result_bm_age = fit_frequency_model(fit_data, BM_AGE_FORMULA)

    offset_val = np.log(val_data["exposure"])
    observed = val_data["recorded_claim_count"]

    pred_bm = result_bm.predict(val_data, offset=offset_val)
    pred_bm_age = result_bm_age.predict(val_data, offset=offset_val)

    deviance_bm = sklearn.metrics.mean_poisson_deviance(observed, pred_bm)
    deviance_bm_age = sklearn.metrics.mean_poisson_deviance(observed, pred_bm_age)

    improvement_pct = 100 * (deviance_bm - deviance_bm_age) / deviance_bm
    results.append(improvement_pct)

print("\nRückgang der mittleren Poisson-Deviance durch die zusätzliche Altersgruppe")
print("Kreuzvalidierung im Trainingsbestand, Fold 1 bis 5 (in %):", np.round(results, 3))

result_final = fit_frequency_model(model_train, BM_AGE_FORMULA)

model_test["age_group"] = pd.cut(model_test["drivage"],
                                  [18, 25, 35, 50, 65, np.inf],
                                  right = False,
                                  labels= ["18-24", "25-34", "35-49", "50-64", "65+"]   
                                  )

pred_final = result_final.predict(model_test, offset=np.log(model_test["exposure"]))
deviance_final = sklearn.metrics.mean_poisson_deviance(model_test["recorded_claim_count"], pred_final)

deviance_baseline_count = sklearn.metrics.mean_poisson_deviance(model_test["recorded_claim_count"], model_test["baseline_count"])
deviance_bm_count = sklearn.metrics.mean_poisson_deviance(model_test["recorded_claim_count"], model_test["predicted_count"])
print("\nSchadenanzahl im Testbestand | mittlere Poisson-Deviance (kleiner ist besser)")
print(f"Baseline: {deviance_baseline_count:.5f}")
print(f"Bonus-Malus: {deviance_bm_count:.5f}")
print(f"Bonus-Malus und Altersgruppe: {deviance_final:.5f}")

model_train["bmgroup"] = np.sign(model_train["bm10"])
summary = model_train.groupby("bmgroup")[["recorded_claim_amount", "recorded_claim_count"]].sum()
summary["avg_claim_amount"] = summary["recorded_claim_amount"] / summary["recorded_claim_count"]

print("\nTrainingsbestand je Bonus-Malus-Gruppe | Schadensumme (€), Anzahl und mittlere Höhe (€)")
print(summary.round(2).to_string())


severity = pd.read_csv("freMTPL2sev.csv", sep=",")

severity_with_split = pd.merge(severity, split, how="left",on="idpol" , validate="many_to_one")

matched_claims = severity_with_split.dropna(subset=["split"])

train_claims = pd.merge(matched_claims, model_train[["idpol", "bmgroup"]], how="inner", on="idpol" , validate="many_to_one")

print("\nSchadenhöhe im Trainingsbestand | Median, 90-%- und 99-%-Quantil je Gruppe (€)")
print(train_claims.groupby("bmgroup")["claim_amount"].quantile([0.5, 0.9, 0.99]).unstack().round(2))

limit = train_claims["claim_amount"].quantile(0.99)
train_claims["claim_amount_capped"] = train_claims["claim_amount"].clip(upper=limit)

print(f"\nMittlere Schadenhöhe je Gruppe (€) | ungekappt und gekappt am 99-%-Quantil aller Trainingsschäden ({limit:.2f} €)")
print(train_claims.groupby("bmgroup")[["claim_amount", "claim_amount_capped"]].mean().round(2))

print("\nTrainingsschäden oberhalb dieser Grenze je Gruppe | Anzahl und Anteil (0 bis 1)")
print((train_claims["claim_amount"] > limit).groupby(train_claims["bmgroup"]).agg(["sum", "mean"]).round(4))


severity_results = []
fold_stats = []

for fold, (fit_idx, val_idx) in enumerate(folds.split(model_train), start=1):
    fit_data = model_train.iloc[fit_idx]
    val_data = model_train.iloc[val_idx]

    fit_claims = train_claims.loc[train_claims["idpol"].isin(fit_data["idpol"])]
    val_claims = train_claims.loc[train_claims["idpol"].isin(val_data["idpol"])]

    overall_mean = fit_claims["claim_amount"].mean()
    group_means = fit_claims.groupby("bmgroup")["claim_amount"].mean()

    group_counts = fit_claims.groupby("bmgroup")["claim_amount"].count()
    weight = group_counts / (group_counts + 1000)
    smoothed_means = weight * group_means + (1 - weight) * overall_mean

    pred_baseline = np.full(len(val_claims), overall_mean)
    pred_group = val_claims["bmgroup"].map(group_means)
    pred_smoothed = val_claims["bmgroup"].map(smoothed_means)

    observed = val_claims["claim_amount"]
    severity_results.append({
        "fold": fold,
        "deviance_baseline": sklearn.metrics.mean_gamma_deviance(observed, pred_baseline),
        "deviance_group": sklearn.metrics.mean_gamma_deviance(observed, pred_group),
        "deviance_smoothed": sklearn.metrics.mean_gamma_deviance(observed, pred_smoothed),
        "max_val_claim": observed.max(),
    })

    #in fold 4 the smoothed performed best, otherwise it was in the middle
    if fold == 4:
        fold4 = val_claims.groupby("bmgroup")["claim_amount"].agg(
            val_count="size",
            val_mean="mean",
        )
        fold4["overall_mean"] = overall_mean
        fold4["group_mean"] = group_means
        fold4["smoothed_mean"] = smoothed_means
        print("\nFold 4 | beobachtete Anzahl und mittlere Höhe der Validierungsschäden je Gruppe")
        print("Zum Vergleich: Gesamtmittel, Gruppenmittel und geglättetes Gruppenmittel aus den Trainingsfolds (€)")
        print(fold4.round(2).to_string())

print("\nSchadenhöhe je Validierungsfold | mittlere Gamma-Deviance und größter Validierungsschaden (€)")
print(pd.DataFrame(severity_results).set_index("fold").round(4).to_string())



test_claims = pd.merge(matched_claims, model_test[["idpol", "bmgroup"]], how="inner", on="idpol" , validate="many_to_one")

overall_mean = train_claims["claim_amount"].mean()
group_means = train_claims.groupby("bmgroup")["claim_amount"].mean()

pred_baseline = np.full(len(test_claims), overall_mean)
pred_group = test_claims["bmgroup"].map(group_means)

observed = test_claims["claim_amount"]

deviance_baseline =sklearn.metrics.mean_gamma_deviance(observed, pred_baseline)
deviance_group = sklearn.metrics.mean_gamma_deviance(observed, pred_group)
print("\nSchadenhöhe im Testbestand | mittlere Gamma-Deviance (kleiner ist besser)")
print(f"Gesamtmittel: {deviance_baseline:.5f}")
print(f"Mittel je Bonus-Malus-Gruppe: {deviance_group:.5f}")

model_test["est_claim"] = model_test["bmgroup"].map(group_means)

model_test["est_claim"] = model_test["est_claim"] * pred_final

model_test["error"] = model_test["est_claim"] - model_test["recorded_claim_amount"]

print("\nPoisson + Gruppenhöhe | Beitrag jeder Bonus-Malus-Gruppe zur Gesamtabweichung (Prozentpunkte)")
print((100 * model_test.groupby("bmgroup")["error"].sum() / model_test["recorded_claim_amount"].sum()).round(2))

bm100 = model_test.loc[model_test["bmgroup"] == 0]

observed_count = bm100["recorded_claim_count"].sum()  # 256
estimate_at_observed_count = observed_count * group_means.loc[0]

claimamount_part = estimate_at_observed_count - bm100["recorded_claim_amount"].sum()
claimcount_part = bm100["est_claim"].sum() - estimate_at_observed_count

print("\nFehlerzerlegung für Policen mit Bonus-Malus 100 im Testbestand (Prognose minus Beobachtung)")
print(f"Beitrag der Schadenhöhe: {claimamount_part:+.2f} €")
print(f"Beitrag der Schadenanzahl: {claimcount_part:+.2f} €")

annual_prediction = model_test["est_claim"] / model_test["exposure"]
model_test["risk_group"] = pd.qcut(
    annual_prediction.round(2), q=5, labels=False, duplicates="drop"
)

est_per_year = model_test.groupby("risk_group")["est_claim"].sum() / model_test.groupby("risk_group")["exposure"].sum()
recorded_per_year = model_test.groupby("risk_group")["recorded_claim_amount"].sum() / model_test.groupby("risk_group")["exposure"].sum()


calibration = pd.DataFrame({
    "Prognostiziert": est_per_year,
    "Beobachtet": recorded_per_year,
}).sort_index()

# Risikogruppen für die Ausgabe ab 1 nummerieren
calibration.index = calibration.index + 1
calibration.index.name = "Risikogruppe"

print("\nSchadenbetrag je Versicherungsjahr im Testbestand (€) | prognostiziert und beobachtet")
print(calibration.round(2).to_string())

figures_dir = Path("figures")
figures_dir.mkdir(exist_ok=True)

# Each model supplies a predicted claim count and a mean amount per claim.
models = {
    "Durchschnitt": (model_test["baseline_count"], overall_mean),
    "Poisson + Ø-Höhe": (pred_final, overall_mean),
    "Poisson + Gruppenhöhe": (pred_final, model_test["bmgroup"].map(group_means)),
}

observed_count = model_test["recorded_claim_count"]
observed_total = model_test["recorded_claim_amount"].sum()

rows = []
for name, (predicted_count, predicted_severity) in models.items():
    predicted_total = (predicted_count * predicted_severity).sum()

    # What would the model predict if it knew each policy's actual claim count?
    total_at_observed_count = (observed_count * predicted_severity).sum()

    rows.append({
        "Modell": name,
        "Prognose": predicted_total,
        "Abweichung (%)": 100 * (predicted_total / observed_total - 1),
        "Häufigkeit": predicted_total - total_at_observed_count,
        "Schadenhöhe": total_at_observed_count - observed_total,
    })

comparison = pd.DataFrame(rows).set_index("Modell")
print(f"\nModellvergleich im Testbestand | beobachteter Gesamtschaden: {observed_total:.2f} €")
print("Prognose und Fehlerbeiträge aus Häufigkeit und Schadenhöhe in Euro")
print(comparison.round(2).to_string())


# 1. Predicted and observed total claim amount
fig, ax = plt.subplots(figsize=(8, 3.8), layout="constrained")

bars = ax.barh(comparison.index, comparison["Prognose"] / 1e6, color="#4477AA")

actual_mio = observed_total / 1e6
actual_label = f"{actual_mio:.2f}".replace(".", ",")
ax.axvline(
    actual_mio, color="#222222", linestyle="--",
    label=f"Beobachtet: {actual_label} Mio. €",
)

amount_labels = [f"{v / 1e6:.2f}".replace(".", ",") for v in comparison["Prognose"]]
pct_labels = [f"{v:+.2f} %".replace(".", ",") for v in comparison["Abweichung (%)"]]
ax.bar_label(bars, labels=amount_labels, label_type="center", color="white")
ax.bar_label(bars, labels=pct_labels, padding=4)

ax.set_xlim(0, 1.16 * max(actual_mio, comparison["Prognose"].max() / 1e6))
ax.invert_yaxis()
ax.set(xlabel="Gesamtschaden (Mio. €)", title="Gesamtschaden im Testbestand")
ax.legend(loc="upper left", bbox_to_anchor=(0, -0.22), frameon=False)
fig.savefig(figures_dir / "01_gesamtschaden.png", dpi=180)


# 2. Contributions of claim frequency and severity to the total error
fig, ax = plt.subplots(figsize=(8, 4.2), layout="constrained")

parts = comparison[["Häufigkeit", "Schadenhöhe"]] / 1_000
parts.plot.barh(ax=ax, width=0.7, color=["#4477AA", "#CC7733"])

for container in ax.containers:
    ax.bar_label(container, fmt="%+.0f", padding=4)

ax.axvline(0, color="#333333", linewidth=1)
ax.invert_yaxis()
ax.margins(x=0.18)
ax.set(
    xlabel="Beitrag zur Abweichung (Tsd. €)",
    ylabel="",
    title="Wie viel des Prognosefehlers entfällt auf Häufigkeit und Höhe?",
)
ax.legend(loc="upper left", bbox_to_anchor=(0, -0.18), ncol=2, frameon=False)
fig.savefig(figures_dir / "02_fehlerzerlegung.png", dpi=180)


# 3. Predicted and observed amount per insurance year by risk group
fig, ax = plt.subplots(figsize=(8, 4.2), layout="constrained")

calibration.plot(ax=ax, marker="o", color=["#4477AA", "#CC7733"])
ax.set(
    title="Schadenbetrag je Versicherungsjahr im Testbestand",
    xlabel="Risikogruppe (von niedriger zu hoher Prognose)",
    ylabel="Euro je Versicherungsjahr",
)
ax.set_xticks(calibration.index)
ax.grid(axis="y", alpha=0.3)
fig.savefig(figures_dir / "03_risikogruppen.png", dpi=180)

gruppe = (model_test["risk_group"] + 1).rename("Risikogruppe")
print("\nRisikogruppe 4 | die zehn häufigsten Kombinationen aus Bonus-Malus und Altersgruppe (Anzahl Policen)")
print(model_test.loc[gruppe == 4, ["bonusmalus", "age_group"]].value_counts().head(10))

print("\nAltersverteilung im gesamten Testbestand und in Risikogruppe 4 (in %)")
print(pd.DataFrame({
    "Alle Testpolicen": model_test["age_group"].value_counts(normalize=True),
    "Risikogruppe 4": model_test.loc[gruppe == 4, "age_group"].value_counts(normalize=True),
}).sort_index().mul(100).round(1))

plt.show()

