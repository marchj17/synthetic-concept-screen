"""Compare the 20-persona panel (v1) with the 40-persona panel (v2), both judge-scored.

Reads the saved results in examples/health-system/results/; makes no API calls.
Run from the project folder:  python analysis/compare_panels.py
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import concept_test as ct  # noqa: E402

RESULTS = Path("examples/health-system/results")
V1, V2 = RESULTS / "v1-judge", RESULTS / "v2"
ORIGINAL = [f"P{i:02d}" for i in range(1, 21)]
IN_MARKET = ["P21", "P22", "P23", "P24", "P26", "P27", "P28", "P31", "P32", "P33", "P36", "P37", "P38"]
OPEN = ["P25", "P29", "P30", "P34", "P35", "P39", "P40"]


def persona_means(folder):
    df = pd.read_csv(folder / "scored_responses.csv")
    return df.groupby(["persona_id", "concept_id"])["score"].mean().unstack("concept_id")


v1, v2 = persona_means(V1), persona_means(V2)

print("CHECK 1 - decoy last?")
print(pd.read_csv(V2 / "summary_by_concept.csv")[["rank", "concept_id", "mean_score", "ci95_low", "ci95_high",
                                                  "sd_across_personas"]].round(2).to_string(index=False))
print(pd.read_csv(V2 / "comparisons_vs_leader.csv").to_string(index=False))  # CSV is already rounded to 3 places

print("\nCHECK 2 - do in-market personas separate the concepts more?")
for name, ids in (("original 20", ORIGINAL), ("new in-market 13", IN_MARKET), ("new open 7", OPEN)):
    g = v2.loc[ids]
    m = g.mean()
    best = m.drop("C4").idxmax()
    lo, hi = ct.ci95(g[best] - g["C4"])
    print(f"  {name:<17} means " + "  ".join(f"{c}={m[c]:.2f}" for c in m.index)
          + f" | spread {m.max() - m.min():.2f} | {best}-C4 = {m[best] - m['C4']:.2f} (95% {lo:.2f} to {hi:.2f})")

print("\nCHECK 3 - stability across repeat runs (v2, all 40)")
df2 = pd.read_csv(V2 / "scored_responses.csv")
print(df2.groupby(["run", "concept_id"])["score"].mean().unstack().round(2).to_string())

print("\nCONSISTENCY - the original 20 personas, v1 run vs v2 run (independent API calls, same inputs)")
a, b = v1.loc[ORIGINAL], v2.loc[ORIGINAL]
print("  concept means v1:", a.mean().round(2).to_dict())
print("  concept means v2:", b.mean().round(2).to_dict())
print(f"  persona x concept correlation: {a.stack().corr(b.stack()):.2f}")
