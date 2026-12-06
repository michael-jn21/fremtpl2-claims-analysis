import numpy as np
import pandas as pd

policies = pd.read_csv("fre_mtpl2_policies.csv", sep=",")

policies = policies.sort_values(by="idpol")

n_train = int(0.8*len(policies))
labels = ["train"] * n_train + ["test"] * (len(policies) - n_train)
ids = np.random.default_rng(42).permutation(policies["idpol"])

split = pd.DataFrame({
    "idpol": ids,
    "split": labels
})
split.to_csv("fre_mtpl2_split.csv", index=False)
policies = pd.merge(policies, split, how= "left",on="idpol" , validate="many_to_one")

#print(policies.groupby("split").size()) #135603 542410

severity = pd.read_csv("freMTPL2sev.csv", sep=",")

severity_with_split = pd.merge(severity, split, how="left",on="idpol" , validate="many_to_one")

matched_claims = severity_with_split.dropna(subset=["split"])

#print(severity_with_split.groupby("split", dropna=False).size()) #195 add in README

train = policies.loc[policies["split"] == "train"]
test = policies.loc[policies["split"] == "test"]

# Estimate claim frequency and mean claim amount from the training data.
train_claim_count = train["recorded_claim_count"].sum() #21115
claims_per_year = train_claim_count / train["exposure"].sum()

train_amounts = matched_claims.loc[
    matched_claims["split"] == "train", "claim_amount"
]
avg_claim_amount = train_amounts.mean()

# Check that the claim-level and policy-level data give the same mean.
avg_from_policies = train["recorded_claim_amount"].sum() / train_claim_count
assert np.isclose(avg_claim_amount, avg_from_policies)

# Predict the total claim amount for the test portfolio.
expected_test_claims = claims_per_year * test["exposure"].sum()
predicted_test_amount = expected_test_claims * avg_claim_amount
observed_test_amount = test["recorded_claim_amount"].sum()

deviation = 100 * (predicted_test_amount / observed_test_amount - 1)
print(f"Baseline deviation on the test set: {deviation:+.2f}%")
#next: find out where the deviation is coming from 

summary = policies.groupby("split")[["exposure", "recorded_claim_count", "recorded_claim_amount"]].sum()

summary["claims_per_100_years"] = 100 * summary["recorded_claim_count"] / summary["exposure"]
summary["avg_claim_amount"] = summary["recorded_claim_amount"] / summary["recorded_claim_count"]

print(summary)
# claims per year are within 1% from each other. avg claim amount is 19% higher for train than test

print(matched_claims.groupby("split")["claim_amount"].agg(["median", "max"]))
#median claim is the same. max is 14x higher in train than test
print(matched_claims.groupby("split")["claim_amount"].max() / matched_claims.groupby("split")["claim_amount"].sum())
#max is 8.24%  of total claim amount for train and 2.74% for test

avg_claim_no_max = train_amounts.drop(train_amounts.idxmax()).mean()
estimate_no_max = expected_test_claims * avg_claim_no_max
deviation_no_max = 100 * (estimate_no_max / observed_test_amount - 1)
print(f"Baseline deviation without the largest training claim: {deviation_no_max:+.2f}%")


