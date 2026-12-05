"""
03_model.py - supervised fraud model on the engineered features, compared with the rules.

Time-based split: train on the first nine months, test on the last three, so the model
is scored on transactions it could not have seen. Writes outputs/model_metrics.csv,
outputs/feature_importance.csv and outputs/charts/precision_recall.png.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import warnings
warnings.filterwarnings("ignore", category=UserWarning)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import average_precision_score, precision_recall_curve, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
(OUT / "charts").mkdir(parents=True, exist_ok=True)

df = pd.read_csv(ROOT / "data" / "clean" / "transactions_clean.csv.gz", parse_dates=["timestamp"])
yes = lambda c: (df[c] == "Yes").astype(int)
X = pd.DataFrame({
    "amount": df["amount"],
    "hour": df["hour"],
    "card_txn_last_1h": df["card_txn_last_1h"],
    "hours_since_prev_card_txn": df["hours_since_prev_card_txn"].fillna(-1),
    "amount_vs_customer_median": df["amount_vs_customer_median"],
    "new_device_for_customer": yes("new_device_for_customer"),
    "small_amount_under_5": yes("small_amount_under_5"),
    "is_transfer": (df["transaction_type"] == "transfer").astype(int),
})
cats = pd.get_dummies(df["merchant_category"], prefix="cat", dtype=int)
X = pd.concat([X, cats], axis=1)
y = df["is_fraud"].to_numpy()

cut = df["timestamp"].min() + pd.DateOffset(months=9)
train, test = (df["timestamp"] < cut).to_numpy(), (df["timestamp"] >= cut).to_numpy()
model = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, max_leaf_nodes=31,
                                       class_weight="balanced", random_state=42)
model.fit(X[train], y[train])
p = model.predict_proba(X[test])[:, 1]

prec, rec, thr = precision_recall_curve(y[test], p)
# threshold giving at least 70% recall with the best precision
ok = np.where(rec[:-1] >= 0.70)[0]
best = ok[np.argmax(prec[ok])]
threshold = thr[best]
pred = (p >= threshold).astype(int)
rules = (df.loc[test, "flagged_by_rules"] == "Yes").astype(int).to_numpy()

base = y[test].mean()
metrics = pd.DataFrame([
    {"method": "Rules (3 rules)", "precision": precision_score(y[test], rules), "recall": recall_score(y[test], rules),
     "alerts": int(rules.sum()), "pr_auc": np.nan},
    {"method": "Gradient boosting model", "precision": precision_score(y[test], pred), "recall": recall_score(y[test], pred),
     "alerts": int(pred.sum()), "pr_auc": average_precision_score(y[test], p)},
])
k = int(rules.sum())
top = np.zeros_like(pred)
top[np.argsort(-p)[:k]] = 1
metrics.loc[len(metrics)] = {"method": "Model, top alerts (same volume as rules)", "precision": precision_score(y[test], top),
                             "recall": recall_score(y[test], top), "alerts": k, "pr_auc": np.nan}
metrics["lift_over_random"] = metrics["precision"] / base
metrics["test_transactions"] = int(test.sum())
metrics["test_fraud_rate"] = base
metrics.round(4).to_csv(OUT / "model_metrics.csv", index=False)
print(metrics.round(4).to_string(index=False))

sub = np.random.RandomState(1).choice(np.where(test)[0], 120000, replace=False)
sub = np.union1d(sub, np.where(test & (y == 1))[0])
imp = permutation_importance(model, X.iloc[sub], y[sub], scoring="average_precision", n_repeats=3, random_state=1)
fi = pd.DataFrame({"feature": X.columns, "importance": imp.importances_mean}).sort_values("importance", ascending=False)
fi.round(4).to_csv(OUT / "feature_importance.csv", index=False)
print(fi.head(8).round(4).to_string(index=False))

fig, ax = plt.subplots(figsize=(6.5, 4.5))
ax.plot(rec, prec, color="#1f6e8c", lw=2, label=f"Model (PR-AUC {metrics.pr_auc[1]:.2f})")
ax.scatter([metrics.recall[0]], [metrics.precision[0]], color="#e07a2e", s=60, zorder=3, label="Rules")
ax.scatter([metrics.recall[2]], [metrics.precision[2]], color="#2e8b57", s=60, zorder=3, marker="s",
           label="Model, same alert volume as rules")
ax.axhline(base, color="#999", ls="--", lw=1, label=f"Random ({base:.2%})")
ax.set_xlabel("Recall (share of fraud caught)")
ax.set_ylabel("Precision (share of alerts that are fraud)")
ax.set_title("Fraud detection on the last three months (held out)", fontsize=11)
ax.legend(frameon=False)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "charts" / "precision_recall.png", dpi=150)
