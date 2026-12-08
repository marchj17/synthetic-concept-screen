"""Planted-concept check: does the tool recover an order written down before the run?

Reads the saved results in examples/health-system/results/; makes no API calls.
Run from the project folder:  python analysis/check_controls.py
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import concept_test as ct  # noqa: E402

RESULTS = Path("examples/health-system/results")
OUT, MAIN = RESULTS / "controls", RESULTS / "v2"
EXPECTED = ["K1", "C4", "K2", "K3"]  # strong > generic > jargon > scolding

summ = pd.read_csv(OUT / "summary_by_concept.csv")
print(summ[["rank", "concept_id", "mean_score", "ci95_low", "ci95_high", "message_match",
            "known_result"]].round(2).to_string(index=False))
observed = summ.sort_values("mean_score", ascending=False)["concept_id"].tolist()
rho = pd.Series(range(4), index=EXPECTED).corr(pd.Series(range(4), index=observed).reindex(EXPECTED))  # positions are ranks, so this is Spearman
print(f"\nExpected order {EXPECTED}\nObserved order {observed}\nRank agreement (Spearman): {rho:.2f}")

df = pd.read_csv(OUT / "scored_responses.csv")
pm = df.groupby(["persona_id", "concept_id"])["score"].mean().unstack()
print("\nNeighbours in the expected order (paired by persona):")
for a, b in zip(EXPECTED, EXPECTED[1:]):
    d = pm[a] - pm[b]
    lo, hi = ct.ci95(d)
    print(f"  {a} - {b}: {d.mean():+.2f} (95% {lo:+.2f} to {hi:+.2f}) -> "
          f"{'clearly apart' if lo > 0 or hi < 0 else 'tied'}")

print("\nOrder in each repeat run:")
for r, g in df.groupby("run"):
    m = g.groupby("concept_id")["score"].mean().sort_values(ascending=False)
    print(f"  run {r}: " + " > ".join(f"{c} {v:.2f}" for c, v in m.items()))

main_c4 = pd.read_csv(MAIN / "scored_responses.csv").query("concept_id == 'C4'")["score"].mean()
here_c4 = df.query("concept_id == 'C4'")["score"].mean()
print(f"\nC4 (same text, same personas) here {here_c4:.2f} vs main v2 run {main_c4:.2f}")
