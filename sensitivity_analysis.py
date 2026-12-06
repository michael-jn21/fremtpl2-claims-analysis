import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

policies = pd.read_csv("fre_mtpl2_policies.csv").sort_values("idpol")
severity = pd.read_csv("freMTPL2sev.csv")

policies["bm10"] = (policies["bonusmalus"] - 100) / 10
policies["bmgroup"] = np.sign(policies["bm10"])
policies["age_group"] = pd.cut(
    policies["drivage"], [18, 25, 35, 50, 65, np.inf],
    right=False, labels=["18-24", "25-34", "35-49", "50-64", "65+"],
)

severity["cap_1000"] = severity["claim_amount"].clip(upper=1_000_000)
severity["cap_500"] = severity["claim_amount"].clip(upper=500_000)

n_train = int(0.8 * len(policies))
results = []

for seed in range(1000):
    positions = np.random.default_rng(seed).permutation(len(policies))
    train = policies.iloc[positions[:n_train]]
    test = policies.iloc[positions[n_train:]]

    claims_per_year = train["recorded_claim_count"].sum() / train["exposure"].sum()
    expected_count = claims_per_year * test["exposure"].sum()

    model = smf.glm(
        formula="recorded_claim_count ~ bm10 + C(age_group)",
        data=train,
        family=sm.families.Poisson(),
        offset=np.log(train["exposure"]),
    )
    result = model.fit()
    pred_count = result.predict(test, offset=np.log(test["exposure"]))

    train_claims = severity.merge(train[["idpol", "bmgroup"]], on="idpol", validate="many_to_one")
    test_claims = severity.merge(test[["idpol"]], on="idpol", validate="many_to_one")

    for amount in ["claim_amount", "cap_1000", "cap_500"]:
        mean_amount = train_claims[amount].mean()
        group_means = train_claims.groupby("bmgroup")[amount].mean()
        observed = test_claims[amount].sum()

        pred_baseline = expected_count * mean_amount
        pred_mean = pred_count.sum() * mean_amount
        pred_group = (pred_count * test["bmgroup"].map(group_means)).sum()

        results.append({
            "Seed": seed,
            "Schadenhöhe": "uncapped" if amount == "claim_amount" else amount,
            "Durchschnitt": 100 * (pred_baseline / observed - 1),
            "Poisson + Ø-Höhe": 100 * (pred_mean / observed - 1),
            "Poisson + Gruppenhöhe": 100 * (pred_group / observed - 1),
        })

comparison_seeds = pd.DataFrame(results).set_index(["Seed", "Schadenhöhe"])
#print("Abweichung vom beobachteten Gesamtschaden je Seed (%)")
#print(comparison_seeds.round(2))

summary = comparison_seeds.abs().groupby("Schadenhöhe", sort=False).mean()
#summary.round(2).to_csv("sensitivity_summary.csv")

#comparison_seeds.to_csv("sensitivity_seeds.csv")

print("\nMittlere Abweichung über die Seeds (%)")
print(comparison_seeds.groupby("Schadenhöhe", sort=False).mean().round(2))

print("\nMittlere absolute Abweichung über die Seeds (%)")
print(comparison_seeds.abs().groupby("Schadenhöhe", sort=False).mean().round(2))

group_wins = comparison_seeds["Poisson + Gruppenhöhe"].abs() < comparison_seeds["Durchschnitt"].abs()

print("\nAnzahl der Splits mit kleinerer absoluter Abweichung als die Baseline")
print(group_wins.groupby(level="Schadenhöhe", sort=False).sum())