"""Tests for the scoring math, parsing, input validation and the mock pipeline.

Run with:  python -m pytest
No API key or network access needed.
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import concept_test as ct

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "health-system"


# ---------------------------------------------------------------- SSR scoring

class OneHotEmbedder:
    """Maps each known phrase to its own axis, so similarities are exact."""

    def __init__(self, vocab):
        self.vocab = {t: i for i, t in enumerate(vocab)}

    def encode(self, texts):
        out = np.zeros((len(texts), len(self.vocab)))
        for r, t in enumerate(texts):
            out[r, self.vocab[t]] = 1.0
        return out


ANCHORS = ["a1", "a2", "a3", "a4", "a5"]


def test_ssr_identical_to_anchor_puts_all_weight_there():
    cfg = {"anchor_sets": [ANCHORS], "ssr_temperature": 1.0}
    emb = OneHotEmbedder(ANCHORS)
    scores, dists = ct.ssr_scores(["a5", "a1"], cfg, emb)
    assert scores[0] == pytest.approx(5.0, abs=1e-6)
    assert scores[1] == pytest.approx(1.0, abs=1e-6)
    assert dists.sum(axis=1) == pytest.approx([1.0, 1.0])


def test_ssr_is_expected_value_of_distribution():
    cfg = {"anchor_sets": [ANCHORS], "ssr_temperature": 1.0}

    class Fixed:
        def encode(self, texts):
            if texts == ANCHORS:
                return np.eye(5)
            # similarities 0.1, 0.2, 0.3, 0.4, 0.5 -> shifted 0, .1, .2, .3, .4
            return np.array([[0.1, 0.2, 0.3, 0.4, 0.5]])

    score, dist = ct.ssr_scores(["x"], cfg, Fixed())
    expected = np.array([0, .1, .2, .3, .4]) / 1.0
    assert dist[0] == pytest.approx(expected, abs=1e-6)
    assert score[0] == pytest.approx((expected * np.arange(1, 6)).sum(), abs=1e-6)


def test_ssr_averages_across_anchor_sets():
    sets = [ANCHORS, ["b1", "b2", "b3", "b4", "b5"]]
    emb = OneHotEmbedder(ANCHORS + sets[1])
    cfg = {"anchor_sets": sets, "ssr_temperature": 1.0}
    # "a5" matches the top of set 1 and nothing in set 2 (uniform there)
    score, _ = ct.ssr_scores(["a5"], cfg, emb)
    assert score[0] == pytest.approx((5.0 + 3.0) / 2, abs=1e-6)


# ---------------------------------------------------------------- parsing

def test_parse_reaction_clean_json():
    text = json.dumps({"reaction": "r", "likelihood": "l", "takeaway": "t", "hesitation": "h"})
    parsed, bad = ct.parse_reaction(text)
    assert not bad and parsed["likelihood"] == "l"


def test_parse_reaction_fenced_json():
    text = '```json\n{"reaction":"r","likelihood":"l","takeaway":"t","hesitation":"h"}\n```'
    parsed, bad = ct.parse_reaction(text)
    assert not bad and parsed["takeaway"] == "t"


def test_parse_json_takes_last_object_when_model_corrects_itself():
    # Real judge reply from the planted-concept run, shortened.
    text = '{"score": 3.5, "message_match": 1}\n\nWait, the score must be an integer... coding it as 4.\n\n{"score": 4, "message_match": 1}'
    assert ct.parse_json_object(text) == {"score": 4, "message_match": 1}
    assert ct.parse_json_object('{"a": {"b": 1}}') == {"a": {"b": 1}}  # nested objects stay whole


def test_parse_reaction_falls_back_without_losing_text():
    parsed, bad = ct.parse_reaction("I just wouldn't go there.")
    assert bad and parsed["likelihood"] == "I just wouldn't go there."


@pytest.mark.parametrize("text,expected", [
    ("nothing", True), ("Nothing.", True), ("[MOCK] nothing", True), ("", True),
    ("Cost and wait times.", False), ("Nothing about parking", False),
])
def test_no_hesitation(text, expected):
    assert ct.no_hesitation(text) is expected


# ---------------------------------------------------------------- inputs

def test_example_inputs_load():
    cfg = ct.load_config(EXAMPLE / "config.json")
    personas = ct.load_personas(EXAMPLE / "personas.csv")
    concepts = ct.load_concepts(EXAMPLE / "concepts.csv", cfg)
    assert len(personas) >= 15 and len(concepts) >= 2
    assert all(len(s) == 5 for s in cfg["anchor_sets"])


def test_duplicate_persona_ids_rejected(tmp_path):
    f = tmp_path / "p.csv"
    f.write_text("persona_id,segment,profile\nP1,A,x\nP1,A,y\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ct.load_personas(f)


def test_brand_blinding(tmp_path):
    f = tmp_path / "c.csv"
    f.write_text("concept_id,name,concept_text\nC1,n,Visit Acme Health today\n", encoding="utf-8")
    cfg = {"blind_brand": True, "brand_name": "Acme Health",
           "blind_brand_replacement": "a regional health system"}
    c = ct.load_concepts(f, cfg)[0]
    assert "Acme" not in c["text"] and "a regional health system" in c["text"]


def test_bad_config_json_gives_readable_error(tmp_path):
    f = tmp_path / "config.json"
    f.write_text('{"model": "x",}', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        ct.load_config(f)
    assert "not valid JSON" in str(e.value)


# ---------------------------------------------------------------- end to end (mock)

def run_cli(*args, cwd):
    return subprocess.run([sys.executable, str(ROOT / "concept_test.py"), *args],
                          cwd=cwd, capture_output=True, text=True)


def test_mock_pipeline_end_to_end_and_resume(tmp_path):
    out = tmp_path / "res"
    r = run_cli("run", "--out", str(out), "--mock", "--limit", "10", cwd=ROOT)
    assert r.returncode == 0, r.stderr
    assert len(ct.load_jsonl(out / "responses.jsonl")) == 10

    r = run_cli("run", "--out", str(out), "--mock", cwd=ROOT)  # resumes, no duplicates
    assert r.returncode == 0, r.stderr
    rows = ct.load_jsonl(out / "responses.jsonl")
    assert len(rows) == len({row["key"] for row in rows}) == len(ct.load_personas(EXAMPLE / "personas.csv")) * 4 * 3

    r = run_cli("report", "--out", str(out), cwd=ROOT)
    assert r.returncode == 0, r.stderr
    for name in ("report.html", "report.md", "verbatims.md", "scored_responses.csv",
                 "summary_by_concept.csv", "comparisons_vs_leader.csv"):
        assert (out / name).exists(), name
    page = (out / "report.html").read_text(encoding="utf-8")
    assert "Mock data" in page and "<svg" in page


def test_pilot_covers_every_concept(tmp_path):
    out = tmp_path / "res"
    assert run_cli("run", "--out", str(out), "--mock", "--limit", "4", cwd=ROOT).returncode == 0
    assert {r["concept_id"] for r in ct.load_jsonl(out / "responses.jsonl")} == {"C1", "C2", "C3", "C4"}


def test_changed_inputs_refused_in_same_folder(tmp_path):
    out = tmp_path / "res"
    assert run_cli("run", "--out", str(out), "--mock", "--limit", "2", cwd=ROOT).returncode == 0
    concepts = tmp_path / "c.csv"
    concepts.write_text("concept_id,name,concept_text\nC1,x,Different copy\n", encoding="utf-8")
    r = run_cli("run", "--out", str(out), "--mock", "--concepts", str(concepts), cwd=ROOT)
    assert r.returncode != 0 and "changed" in r.stderr


def test_missing_api_key_fails_before_any_work(tmp_path, monkeypatch):
    out = tmp_path / "res"
    env_free = {k: v for k, v in __import__("os").environ.items() if k != "ANTHROPIC_API_KEY"}
    # Run a copy: next to the project's .env the script would load the key and start a real, paid run.
    for name in ("concept_test.py", "html_report.py"):
        (tmp_path / name).write_bytes((ROOT / name).read_bytes())
    r = subprocess.run([sys.executable, str(tmp_path / "concept_test.py"), "run", "--out", str(out)],
                       cwd=ROOT, capture_output=True, text=True, env=env_free)
    assert r.returncode != 0
    assert "ANTHROPIC_API_KEY" in r.stderr
    assert not out.exists()
