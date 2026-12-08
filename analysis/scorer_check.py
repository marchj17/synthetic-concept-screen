"""Scorer check: score 10 hand-written answers of known level (1-5) with each candidate scorer.

A scorer that can't put these in order can't be trusted to rank concepts. This check uses no
concepts, so it can pick a scorer without peeking at which concept wins.

Run from the project folder:
    python analysis/scorer_check.py            # local embedding models, free
    python analysis/scorer_check.py --judge    # the Claude judge, 10 API calls (about $0.01)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import concept_test as ct  # noqa: E402

PROBES = [  # (level, text): two independently worded sets
    (1, "Not at all. This ad actually puts me off them."),
    (2, "Not very likely just from this. An ad alone isn't going to make me switch doctors."),
    (3, "Maybe. I'd look into it if a friend recommended them."),
    (4, "Pretty likely. This is exactly what I need, I'd book with them next time."),
    (5, "Very likely, I'm going to switch to them for my family's care."),
    (1, "No way. If anything this makes me trust them less, and I'd avoid them."),
    (2, "Probably not. It's a nice ad, but I'm happy where I go now and this doesn't change that."),
    (3, "Hard to say. It doesn't really change much for me either way."),
    (4, "I'd lean toward them. Next time something comes up, I'll probably check them first."),
    (5, "Definitely. I'm calling them this week to move my care over."),
]
levels = np.array([p[0] for p in PROBES])
texts = [p[1] for p in PROBES]
cfg = ct.load_config(Path("examples/health-system/config.json"))


def show(name, scores):
    s = pd.Series(scores, dtype=float)
    rho = s.rank().corr(pd.Series(levels).rank())  # Spearman without needing scipy, as in concept_test.py
    by_level = s.groupby(levels).mean().round(2).tolist()
    print(f"{name:<38} spearman={rho:.2f}  range={s.min():.2f}-{s.max():.2f}  mean by level 1..5={by_level}")


if "--judge" in sys.argv:
    client = ct.ClaudeClient(cfg)
    out = []
    for t in texts:
        r = client.call(None, [{"type": "text", "text": ct.judge_prompt(
            {"likelihood": t, "reaction": t, "takeaway": ""}, {"intended_message": ""}, cfg)}], max_tokens=1500)
        out.append((ct.parse_json_object(r["text"]) or {}).get("score"))
    show(f"judge ({cfg['model']})", out)
else:
    for model in ("sentence-transformers/all-MiniLM-L6-v2", "sentence-transformers/all-mpnet-base-v2",
                  "BAAI/bge-base-en-v1.5"):
        scores, _ = ct.ssr_scores(texts, cfg, ct.Embedder(model))
        show(f"ssr {model.split('/')[-1]}", scores)
