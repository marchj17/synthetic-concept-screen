#!/usr/bin/env python3
"""
concept_test.py - Synthetic-respondent screening for campaign concepts.

WHAT IT DOES
  Shows each campaign concept to each synthetic persona (one concept per
  request, "monadic" testing), several times each, using the Claude API.
  Each persona writes a free-text reaction. The reaction is then converted
  into a 1-5 likelihood score, either with a second "judge" call to Claude
  (the default) or with Semantic Similarity Rating (SSR).

  SSR is adapted from Maier et al. (2025), "LLMs Reproduce Human Purchase
  Intent via Semantic Similarity", https://arxiv.org/abs/2510.08338 .
  This is an adaptation (different embedding model, different anchor
  statements, a brand-consideration question), not a replication,
  so the paper's accuracy figures do not transfer to this script.

WHAT IT IS FOR
  Screening and ranking concepts, and generating hypotheses for a focus
  group. It is NOT a substitute for research with real people.

COMMANDS
  python concept_test.py check  --out results/NAME
  python concept_test.py run    --out results/NAME [--limit N] [--mock]
  python concept_test.py report --out results/NAME [--mock]

  Inputs default to examples/health-system/. See README.md and docs/GUIDE.md.
"""

import argparse
import base64
import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError:
    sys.exit(
        "ERROR: pandas/numpy are not installed.\n"
        "Activate your virtual environment and run:  pip install -r requirements.txt"
    )

from html_report import write_html_report  # noqa: E402

HERE = Path(__file__).resolve().parent


def load_dotenv(path=HERE / ".env"):
    """Read KEY=value lines from a local .env file (never committed; see .gitignore).
    Values already set in the environment win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        val = val.strip().strip('"').strip("'")
        if key and val and not os.environ.get(key):
            os.environ[key] = val


load_dotenv()
EXAMPLE = Path("examples") / "health-system"
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif", ".webp": "image/webp"}
MAX_IMAGE_BYTES = 7_000_000  # raw bytes; base64 adds ~33%, API limit is 10 MB base64
LIKELIHOOD_KEYS = ["reaction", "likelihood", "takeaway", "hesitation"]


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def say(msg=""):
    print(msg, flush=True)


def fail(msg):
    sys.exit(f"\nERROR: {msg}\n")


def no_hesitation(text):
    """True when a stated hesitation amounts to 'nothing'."""
    t = re.sub(r"^\[mock\]\s*", "", str(text or "").strip().lower()).strip(".\"' !")
    return t in ("", "nothing", "none", "no", "n/a", "nothing really", "not really")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def read_csv(path):
    """Read a CSV saved by Excel or a text editor (handles UTF-8, BOM, Windows-1252)."""
    for enc in ("utf-8-sig", "cp1252"):
        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=enc)
            df.columns = [c.strip() for c in df.columns]
            return df
        except UnicodeDecodeError:
            continue
    fail(f"Could not read {path}. In Excel use File > Save As > 'CSV UTF-8'.")


def resolve(path_str, base):
    p = Path(path_str)
    return p if p.is_absolute() else (base / p)


# --------------------------------------------------------------------------
# Loading and validating inputs
# --------------------------------------------------------------------------

def load_config(path):
    if not path.exists():
        fail(f"Config file not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        fail(f"config.json is not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}\n"
             "Common causes: a missing comma between items, a trailing comma before } or ], "
             "or curly 'smart quotes' instead of straight \" quotes.")
    defaults = {
        "model": "claude-sonnet-5-5",
        "effort": "low",
        "max_tokens": 3000,
        "runs_per_pair": 3,
        "max_workers": 4,
        "scorer": "judge",
        "embedding_model": "BAAI/bge-base-en-v1.5",
        "ssr_temperature": 1.0,
        "brand_name": "",
        "blind_brand": False,
        "blind_brand_replacement": "a regional health system",
        "concept_intro": "Imagine you come across the following advertisement.",
        "question": "",
        "anchor_sets": [],
        "price_per_million_input_tokens": None,
        "price_per_million_output_tokens": None,
    }
    for k, v in defaults.items():
        cfg.setdefault(k, v)
    if not cfg["question"]:
        fail("config.json: 'question' is empty.")
    if cfg["scorer"] not in ("ssr", "judge"):
        fail("config.json: 'scorer' must be \"ssr\" or \"judge\".")
    if cfg["scorer"] == "ssr":
        if not cfg["anchor_sets"]:
            fail("config.json: 'anchor_sets' is empty (needed when scorer is \"ssr\").")
        for i, s in enumerate(cfg["anchor_sets"], 1):
            if len(s) != 5 or not all(isinstance(x, str) and x.strip() for x in s):
                fail(f"config.json: anchor set #{i} must be a list of exactly 5 non-empty "
                     "statements, ordered from 1 (least likely) to 5 (most likely).")
    if cfg["effort"] not in (None, "", "low", "medium", "high", "xhigh", "max"):
        fail("config.json: 'effort' must be one of low, medium, high, xhigh, max (or empty).")
    try:
        cfg["runs_per_pair"] = int(cfg["runs_per_pair"])
        cfg["max_workers"] = int(cfg["max_workers"])
        cfg["max_tokens"] = int(cfg["max_tokens"])
    except (TypeError, ValueError):
        fail("config.json: runs_per_pair, max_workers and max_tokens must be whole numbers.")
    if cfg["runs_per_pair"] < 1 or cfg["max_workers"] < 1:
        fail("config.json: runs_per_pair and max_workers must be at least 1.")
    return cfg


def load_personas(path):
    if not path.exists():
        fail(f"Personas file not found: {path}")
    df = read_csv(path)
    missing = {"persona_id", "segment", "profile"} - set(df.columns)
    if missing:
        fail(f"{path.name} is missing column(s): {', '.join(sorted(missing))}. "
             "Required columns: persona_id, segment, profile.")
    df = df[df["persona_id"].str.strip() != ""].copy()
    if df.empty:
        fail(f"{path.name} has no personas.")
    dupes = df["persona_id"][df["persona_id"].duplicated()].unique()
    if len(dupes):
        fail(f"{path.name} has duplicate persona_id values: {', '.join(dupes)}")
    extra_cols = [c for c in df.columns if c not in ("persona_id", "segment", "profile")]
    personas = []
    for _, row in df.iterrows():
        text = row["profile"].strip()
        extras = [f"{c}: {row[c].strip()}" for c in extra_cols if row[c].strip()]
        if extras:
            text = (text + "\n" if text else "") + "\n".join(extras)
        if not text:
            fail(f"Persona {row['persona_id']} has an empty profile.")
        personas.append({"persona_id": row["persona_id"].strip(),
                         "segment": row["segment"].strip() or "(none)",
                         "profile": text})
    return personas


def load_concepts(path, cfg, strict=True):
    if not path.exists():
        fail(f"Concepts file not found: {path}")
    base = path.parent
    df = read_csv(path)
    missing = {"concept_id", "name"} - set(df.columns)
    if missing:
        fail(f"{path.name} is missing column(s): {', '.join(sorted(missing))}.")
    for col in ("concept_text", "text_file", "image_file", "intended_message", "known_result"):
        if col not in df.columns:
            df[col] = ""
    df = df[df["concept_id"].str.strip() != ""].copy()
    if df.empty:
        fail(f"{path.name} has no concepts.")
    dupes = df["concept_id"][df["concept_id"].duplicated()].unique()
    if len(dupes):
        fail(f"{path.name} has duplicate concept_id values: {', '.join(dupes)}")

    concepts = []
    for _, row in df.iterrows():
        cid = row["concept_id"].strip()
        text = row["concept_text"].strip()
        if row["text_file"].strip():
            tf = resolve(row["text_file"].strip(), base)
            if tf.exists():
                file_text = tf.read_text(encoding="utf-8-sig").strip()
                text = (text + "\n\n" + file_text).strip() if text else file_text
            elif strict:
                fail(f"Concept {cid}: text_file not found: {tf}")
        image = None
        if row["image_file"].strip() and not strict:
            pass  # report time: only metadata is needed, not the image itself
        elif row["image_file"].strip():
            img = resolve(row["image_file"].strip(), base)
            if not img.exists():
                fail(f"Concept {cid}: image_file not found: {img}")
            ext = img.suffix.lower()
            if ext not in IMAGE_TYPES:
                fail(f"Concept {cid}: image must be PNG, JPG, GIF or WEBP (got {ext}). "
                     "For a PDF, export each page as a PNG.")
            if img.stat().st_size > MAX_IMAGE_BYTES:
                fail(f"Concept {cid}: image is {img.stat().st_size/1e6:.1f} MB. "
                     "Export a smaller version (under 7 MB; a 2000px-wide JPG is plenty).")
            image = str(img)
        if not text and not image and strict:
            fail(f"Concept {cid} has no concept_text, text_file or image_file.")
        if cfg.get("blind_brand") and cfg.get("brand_name"):
            text = re.sub(re.escape(cfg["brand_name"]), cfg["blind_brand_replacement"],
                          text, flags=re.IGNORECASE)
        concepts.append({
            "concept_id": cid,
            "name": row["name"].strip() or cid,
            "text": text,
            "image": image,
            "intended_message": row["intended_message"].strip(),
            "known_result": row["known_result"].strip(),
        })
    return concepts


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------

def system_prompt(persona):
    return (
        "You are taking part in a market research interview. You are playing the "
        "real person described below. Stay completely in character for the whole "
        "answer.\n\n"
        "Answer the way this person actually would, in their own voice and vocabulary. "
        "Real people are often indifferent, distracted, skeptical, confused or annoyed "
        "by advertising, and most ads do not change what they do. If that is how this "
        "person would react, say so plainly. Do not be polite on the advertiser's behalf, "
        "do not give marketing advice, and never mention being an AI or role-playing.\n\n"
        f"THE PERSON YOU ARE:\n{persona['profile']}"
    )


def user_text(concept, cfg):
    shown = concept["text"] if concept["text"] else "(See the image above.)"
    if concept["image"] and concept["text"]:
        shown = "(The image above is the ad. Accompanying copy:)\n" + concept["text"]
    return (
        f"{cfg['concept_intro']}\n\n"
        "----- AD -----\n"
        f"{shown}\n"
        "----- END OF AD -----\n\n"
        "Answer as yourself, in your own words:\n"
        "1. Your honest, gut reaction to this ad (3-5 sentences).\n"
        f"2. {cfg['question']} Explain in your own words. Do not give a number or rating.\n"
        "3. In one sentence: what is the main thing this ad is telling you?\n"
        "4. In one sentence: what, if anything, would make you hesitate or put you off? "
        "Say \"nothing\" if nothing.\n\n"
        "Reply with ONLY a JSON object, no other text, with exactly these keys:\n"
        '{"reaction": "...", "likelihood": "...", "takeaway": "...", "hesitation": "..."}'
    )


def build_content(concept, cfg):
    content = []
    if concept["image"]:
        img = Path(concept["image"])
        data = base64.standard_b64encode(img.read_bytes()).decode("ascii")
        content.append({"type": "image", "source": {
            "type": "base64", "media_type": IMAGE_TYPES[img.suffix.lower()], "data": data}})
    content.append({"type": "text", "text": user_text(concept, cfg)})
    return content


def judge_prompt(row, concept, cfg):
    intended = concept["intended_message"] or "(none provided)"
    return (
        "You are coding open-ended market research responses. A respondent saw an ad "
        "and answered questions about it. Code their answer exactly as written; do not "
        "add your own opinion of the ad.\n\n"
        f"QUESTION THEY ANSWERED: {cfg['question']}\n"
        f"THEIR ANSWER: {row['likelihood']}\n"
        f"THEIR GENERAL REACTION: {row['reaction']}\n\n"
        f"THEIR STATED TAKEAWAY: {row['takeaway']}\n"
        f"THE AD'S INTENDED MESSAGE: {intended}\n\n"
        "Return ONLY a JSON object:\n"
        '{"score": <integer 1-5, where 1 = definitely would not, 3 = unsure / no change, '
        '5 = definitely would>, '
        '"message_match": <0, 0.5 or 1: did their takeaway match the intended message? '
        'Use null if no intended message was provided>}'
    )


# --------------------------------------------------------------------------
# Parsing model output
# --------------------------------------------------------------------------

def parse_json_object(text):
    """Return the last JSON object in the text: a model sometimes corrects itself and repeats it."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
    decoder, found, i = json.JSONDecoder(), None, cleaned.find("{")
    while i != -1:
        try:
            obj, end = decoder.raw_decode(cleaned, i)
            found = obj if isinstance(obj, dict) else found
            i = cleaned.find("{", end)
        except json.JSONDecodeError:
            i = cleaned.find("{", i + 1)
    return found


def parse_reaction(text):
    obj = parse_json_object(text)
    if obj and all(k in obj for k in LIKELIHOOD_KEYS):
        return {k: str(obj[k]).strip() for k in LIKELIHOOD_KEYS}, False
    # Fall back: keep the raw text so nothing is lost; flag it.
    raw = text.strip()
    return {"reaction": raw, "likelihood": raw, "takeaway": "", "hesitation": ""}, True


# --------------------------------------------------------------------------
# API client (real and mock)
# --------------------------------------------------------------------------

class ClaudeClient:
    def __init__(self, cfg):
        try:
            import anthropic
        except ImportError:
            fail("The 'anthropic' package is not installed. Run:  pip install -r requirements.txt")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            fail("ANTHROPIC_API_KEY is not set in this terminal window.\n"
                 "Put it in a file named .env in the project folder (see README). (To test without a key, add --mock.)")
        self.anthropic = anthropic
        self.client = anthropic.Anthropic(max_retries=6)
        self.cfg = cfg

    def call(self, system, content, max_tokens=None):
        kwargs = dict(model=self.cfg["model"],
                      max_tokens=max_tokens or self.cfg["max_tokens"],
                      messages=[{"role": "user", "content": content}])
        if system:
            kwargs["system"] = system
        if self.cfg.get("effort"):
            kwargs["output_config"] = {"effort": self.cfg["effort"]}
        resp = self.client.messages.create(**kwargs)
        text = "".join(getattr(b, "text", "") for b in resp.content if b.type == "text")
        return {"text": text,
                "input_tokens": resp.usage.input_tokens,
                "output_tokens": resp.usage.output_tokens,
                "stop_reason": resp.stop_reason}

    def is_fatal(self, err):
        a = self.anthropic
        return isinstance(err, (a.AuthenticationError, a.PermissionDeniedError,
                                a.NotFoundError, a.BadRequestError))


class MockClient:
    """Fake responses so you can test the whole pipeline for free, with no API key."""

    PHRASES = {
        1: ("No chance I'd pick this place.", "This leaves me cold."),
        2: ("I probably wouldn't choose them for my care.", "It doesn't do much for me."),
        3: ("I'm not sure whether I'd choose them; it could go either way.", "It's fine, I guess."),
        4: ("I would probably choose them for my care.", "This is pretty appealing."),
        5: ("I would definitely choose them for my care.", "This really speaks to me."),
    }

    def __init__(self, cfg):
        self.cfg = cfg

    def call(self, system, content, max_tokens=None):
        text = content[-1]["text"] if isinstance(content, list) else str(content)
        seed = int(sha((system or "") + text + str(random.random())), 16)
        rng = random.Random(seed)
        # Concepts get a stable "true" appeal from their text so a winner emerges.
        appeal = 2 + (int(sha(text[:400]), 16) % 300) / 100.0
        level = int(min(5, max(1, round(rng.gauss(appeal, 0.9)))))
        if "coding open-ended" in text:
            return {"text": json.dumps({"score": level, "message_match": rng.choice([0, 0.5, 1])}),
                    "input_tokens": 0, "output_tokens": 0, "stop_reason": "end_turn"}
        likely, gut = self.PHRASES[level]
        return {"text": json.dumps({
                    "reaction": f"[MOCK] {gut} The ad is clear enough but I've seen a lot like it.",
                    "likelihood": f"[MOCK] {likely}",
                    "takeaway": "[MOCK] They want me to know they have good doctors close by.",
                    "hesitation": rng.choice(["[MOCK] nothing", "[MOCK] Cost and wait times."])}),
                "input_tokens": 0, "output_tokens": 0, "stop_reason": "end_turn"}

    def is_fatal(self, err):
        return False


# --------------------------------------------------------------------------
# Embeddings for SSR
# --------------------------------------------------------------------------

class Embedder:
    def __init__(self, model_name):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            fail("sentence-transformers is not installed, so the \"ssr\" scorer can't run.\n"
                 "Either run:  pip install sentence-transformers\n"
                 "or set \"scorer\": \"judge\" in config.json (see docs/GUIDE.md, Troubleshooting).")
        say(f"Loading embedding model {model_name} (first time downloads it)...")
        self.model = SentenceTransformer(model_name)

    def encode(self, texts):
        return np.asarray(self.model.encode(list(texts), normalize_embeddings=True,
                                            show_progress_bar=False))


class MockEmbedder:
    """Hashed bag-of-words vectors. Only for --mock testing; meaningless otherwise."""

    def encode(self, texts):
        out = np.zeros((len(texts), 512))
        for i, t in enumerate(texts):
            for w in re.findall(r"[a-z']+", t.lower()):
                out[i, int(sha(w), 16) % 512] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return out / norms


def ssr_scores(texts, cfg, embedder):
    """Return (expected score 1-5, list of 5 probabilities) for each text.

    For each anchor set: cosine similarity between the text and each of the 5
    anchor statements, minus the smallest of the 5, normalized to sum to 1
    (optionally sharpened by ssr_temperature). Distributions are averaged
    across anchor sets; the score is the expected value of that distribution.
    """
    vecs = embedder.encode(texts)
    dists = np.zeros((len(texts), 5))
    temp = float(cfg.get("ssr_temperature") or 1.0)
    for anchors in cfg["anchor_sets"]:
        a = embedder.encode(anchors)
        sims = vecs @ a.T                                   # (n, 5)
        shifted = sims - sims.min(axis=1, keepdims=True)
        shifted = np.power(shifted + 1e-9, 1.0 / temp)
        dists += shifted / shifted.sum(axis=1, keepdims=True)
    dists /= len(cfg["anchor_sets"])
    expected = dists @ np.arange(1, 6)
    return expected, dists


# --------------------------------------------------------------------------
# Output folder bookkeeping
# --------------------------------------------------------------------------

def paths_for(out):
    return {"responses": out / "responses.jsonl",
            "errors": out / "errors.jsonl",
            "manifest": out / "run_manifest.json",
            "inputs": out / "inputs_snapshot"}


def input_fingerprint(personas, concepts, cfg):
    relevant = {k: cfg[k] for k in ("model", "effort", "question", "concept_intro",
                                     "blind_brand", "blind_brand_replacement", "brand_name")}
    def img_hash(p):
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12] if p else None
    blob = json.dumps({"p": personas, "c": [{**c, "image": img_hash(c["image"])} for c in concepts],
                       "cfg": relevant}, sort_keys=True)
    return sha(blob)


def load_jsonl(path):
    rows = []
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass  # a half-written last line from an interrupted run
    return rows


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def load_all(args):
    cfg = load_config(resolve(args.config, Path.cwd()))
    personas = load_personas(resolve(args.personas, Path.cwd()))
    concepts = load_concepts(resolve(args.concepts, Path.cwd()), cfg)
    return cfg, personas, concepts


def cmd_check(args):
    cfg, personas, concepts = load_all(args)
    n_calls = len(personas) * len(concepts) * cfg["runs_per_pair"]
    segs = pd.Series([p["segment"] for p in personas]).value_counts()
    say("\nINPUTS LOOK VALID\n")
    say(f"Personas: {len(personas)}")
    for seg, n in segs.items():
        say(f"   {seg}: {n}")
    say(f"Concepts: {len(concepts)}")
    for c in concepts:
        bits = []
        if c["text"]:
            bits.append(f"{len(c['text'].split())} words of text")
        if c["image"]:
            bits.append(f"image {Path(c['image']).name}")
        if c["intended_message"]:
            bits.append("intended message set")
        if c["known_result"]:
            bits.append(f"known result: {c['known_result']}")
        say(f"   {c['concept_id']} - {c['name']} ({'; '.join(bits)})")
    say(f"\nModel: {cfg['model']}   Effort: {cfg['effort'] or '(API default)'}   "
        f"Scorer: {cfg['scorer']}")
    say(f"Runs per persona x concept: {cfg['runs_per_pair']}")
    say(f"API calls for a full run: {len(personas)} x {len(concepts)} x "
        f"{cfg['runs_per_pair']} = {n_calls}"
        + (f"  (+{n_calls} judge calls at report time)" if cfg["scorer"] == "judge" else ""))
    if len(personas) < 15:
        say("NOTE: fewer than 15 personas. Results will be very noisy; fine for a test, "
            "thin for a decision.")
    if cfg.get("blind_brand") and cfg.get("brand_name"):
        say(f"Brand blinding ON: '{cfg['brand_name']}' -> '{cfg['blind_brand_replacement']}' "
            "in concept text (images are NOT blinded).")
    p, c = personas[0], concepts[0]
    say("\n" + "=" * 70)
    say(f"EXACTLY WHAT THE MODEL SEES (persona {p['persona_id']}, concept {c['concept_id']})")
    say("=" * 70)
    say("[SYSTEM]\n" + system_prompt(p))
    say("\n[USER]" + (f"\n<image: {Path(c['image']).name}>" if c["image"] else ""))
    say(user_text(c, cfg))
    say("=" * 70)
    say("\nNext step: a small paid pilot, e.g.\n"
        f"   python concept_test.py run --out {args.out} --limit 6")


def cmd_run(args):
    cfg, personas, concepts = load_all(args)
    client = MockClient(cfg) if args.mock else ClaudeClient(cfg)  # checks the API key first
    out = resolve(args.out, Path.cwd())
    out.mkdir(parents=True, exist_ok=True)
    P = paths_for(out)
    fp = input_fingerprint(personas, concepts, cfg)

    if P["manifest"].exists():
        old = json.loads(P["manifest"].read_text(encoding="utf-8"))
        if old.get("fingerprint") != fp and not args.force:
            fail(f"The personas, concepts or key config settings have changed since this "
                 f"folder ({out}) was first run, so new and old answers would be mixed.\n"
                 f"Use a NEW --out folder (recommended), or add --force to mix them anyway.")
        if bool(old.get("mock")) != bool(args.mock) and not args.force:
            fail("This folder was created in a different mode (mock vs real). Use a new --out folder.")
    manifest = {"fingerprint": fp, "mock": bool(args.mock), "created": datetime.now().isoformat(),
                "config": cfg, "personas_file": str(args.personas), "concepts_file": str(args.concepts)}
    P["manifest"].write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    P["inputs"].mkdir(exist_ok=True)
    for f in (args.personas, args.concepts, args.config):
        src = resolve(f, Path.cwd())
        shutil.copy2(src, P["inputs"] / src.name)

    done = {r["key"] for r in load_jsonl(P["responses"])}
    jobs = []
    for run in range(1, cfg["runs_per_pair"] + 1):
        for p in personas:
            for c in concepts:
                key = f"{p['persona_id']}|{c['concept_id']}|{run}"
                if key not in done:
                    jobs.append((key, run, p, c))
    random.Random(42).shuffle(jobs)
    # Then take one job per concept in turn, so a --limit pilot covers every concept.
    count, ranked = {}, []
    for job in jobs:
        cid = job[3]["concept_id"]
        count[cid] = count.get(cid, 0) + 1
        ranked.append((count[cid], job))
    jobs = [job for _, job in sorted(ranked, key=lambda x: x[0])]
    total = len(personas) * len(concepts) * cfg["runs_per_pair"]
    if args.limit:
        jobs = jobs[:args.limit]
    say(f"\n{len(done)} of {total} responses already saved in {out}.")
    if not jobs:
        say("Nothing left to do. Next:  python concept_test.py report --out " + str(args.out)
            + (" --mock" if args.mock else ""))
        return
    say(f"Requesting {len(jobs)} now with {cfg['max_workers']} at a time"
        f"{' (MOCK MODE - no API calls, no cost)' if args.mock else ''}...\n")

    lock = threading.Lock()
    stop = threading.Event()
    counts = {"ok": 0, "err": 0, "parse": 0, "in": 0, "out": 0}
    content_cache = {}
    t0 = time.time()

    def work(job):
        key, run, p, c = job
        if stop.is_set():
            return
        if c["concept_id"] not in content_cache:
            content_cache[c["concept_id"]] = build_content(c, cfg)
        try:
            r = client.call(system_prompt(p), content_cache[c["concept_id"]])
        except Exception as e:  # noqa: BLE001
            with lock:
                counts["err"] += 1
                with open(P["errors"], "a", encoding="utf-8") as f:
                    f.write(json.dumps({"key": key, "time": datetime.now().isoformat(),
                                        "error": f"{type(e).__name__}: {e}"}) + "\n")
            if client.is_fatal(e):
                stop.set()
                raise
            return
        parsed, bad = parse_reaction(r["text"])
        row = {"key": key, "persona_id": p["persona_id"], "segment": p["segment"],
               "concept_id": c["concept_id"], "concept_name": c["name"], "run": run,
               **parsed, "parse_error": bad, "stop_reason": r["stop_reason"],
               "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"],
               "model": cfg["model"], "time": datetime.now().isoformat()}
        with lock:
            with open(P["responses"], "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            counts["ok"] += 1
            counts["parse"] += int(bad)
            counts["in"] += r["input_tokens"]
            counts["out"] += r["output_tokens"]
            n = counts["ok"] + counts["err"]
            if n % 10 == 0 or n == len(jobs):
                say(f"  {n}/{len(jobs)} done ({counts['err']} errors, "
                    f"{time.time() - t0:.0f}s elapsed)")

    fatal = None
    try:
        with ThreadPoolExecutor(max_workers=cfg["max_workers"]) as pool:
            futures = [pool.submit(work, j) for j in jobs]
            for fut in as_completed(futures):
                try:
                    fut.result()
                except Exception as e:  # noqa: BLE001
                    fatal = fatal or e
    except KeyboardInterrupt:
        stop.set()
        say("\nStopped by you. Everything finished so far is saved; run the same command "
            "again to continue where it left off.")
        sys.exit(1)

    say(f"\nSaved {counts['ok']} new responses ({counts['parse']} needed fallback parsing). "
        f"Errors: {counts['err']}.")
    if not args.mock:
        say(f"Tokens this session: {counts['in']:,} input, {counts['out']:,} output.")
    if fatal:
        explain_fatal(fatal, cfg)
    elif counts["err"]:
        say(f"Some requests failed (details in {P['errors'].name}). Run the same command again "
            "to retry only the missing ones.")
    remaining = total - len(done) - counts["ok"]
    say(f"{remaining} of {total} responses still to collect." if remaining > 0
        else "All responses collected.")
    say(f"Next:  python concept_test.py report --out {args.out}" + (" --mock" if args.mock else ""))


def explain_fatal(err, cfg):
    name = type(err).__name__
    msg = str(err)
    say("\n" + "!" * 70)
    say(f"STOPPED: {name}")
    if name == "AuthenticationError":
        say("Your API key was rejected. Re-copy it from the Claude Console and set "
            "ANTHROPIC_API_KEY again.")
    elif name == "PermissionDeniedError":
        say("Your key isn't allowed to do this. Check billing/credits and workspace "
            "permissions in the Claude Console.")
    elif name == "NotFoundError":
        say(f"Model '{cfg['model']}' wasn't found. Check the 'model' value in config.json "
            "for typos.")
    elif name == "BadRequestError":
        say("The API rejected the request. Common causes: an image over the size limit, "
            "an 'effort' value this model doesn't accept, or low credit balance.")
    say(f"Details: {msg[:600]}")
    say("!" * 70)
    sys.exit(1)


def ci95(values):
    v = np.asarray(values, dtype=float)
    v = v[~np.isnan(v)]
    if len(v) < 2:
        return (float("nan"), float("nan"))
    half = 1.96 * v.std(ddof=1) / math.sqrt(len(v))
    return (v.mean() - half, v.mean() + half)


def fmt(x, nd=2):
    return "" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def md_table(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |",
             "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(str(r[c]).replace("|", "/").replace("\n", " ")
                                       for c in cols) + " |")
    return "\n".join(lines)


def cmd_report(args):
    out = resolve(args.out, Path.cwd())
    P = paths_for(out)
    if not P["manifest"].exists():
        fail(f"No run found in {out}. Run the 'run' command first.")
    manifest = json.loads(P["manifest"].read_text(encoding="utf-8"))
    if args.config:
        cfg = load_config(resolve(args.config, Path.cwd()))
        say(f"Scoring settings (scorer, anchors, prices) from: {args.config}")
    else:
        cfg = manifest["config"]
    mock = bool(args.mock or manifest.get("mock"))
    rows = load_jsonl(P["responses"])
    if not rows:
        fail(f"No responses saved in {out} yet.")
    df = pd.DataFrame(rows).drop_duplicates("key", keep="last")

    # Concept metadata (intended message, known result) from the snapshot of concepts.csv
    snap = P["inputs"] / Path(manifest["concepts_file"]).name
    concepts = ({c["concept_id"]: c for c in load_concepts(snap, cfg, strict=False)}
                if snap.exists() else {})

    # ---- scoring ------------------------------------------------------------
    say(f"\nScoring {len(df)} responses with the '{cfg['scorer']}' method...")
    df["message_match"] = np.nan
    if cfg["scorer"] == "ssr":
        embedder = MockEmbedder() if mock else Embedder(cfg["embedding_model"])
        scores, dists = ssr_scores(df["likelihood"].fillna("").tolist(), cfg, embedder)
        df["score"] = scores
        for k in range(5):
            df[f"p{k + 1}"] = dists[:, k]
        # Message match: cosine similarity between the stated takeaway and intended message.
        for cid, grp in df.groupby("concept_id"):
            intended = concepts.get(cid, {}).get("intended_message", "")
            if intended:
                tvecs = embedder.encode(grp["takeaway"].fillna("").tolist())
                ivec = embedder.encode([intended])[0]
                df.loc[grp.index, "message_match"] = tvecs @ ivec
    else:
        cache_path = out / "judge_scores.jsonl"
        # Unparseable judge replies are retried on the next report instead of staying unscored.
        cache = {r["key"]: r for r in load_jsonl(cache_path) if r.get("score") is not None}
        todo = df[~df["key"].isin(cache)]
        if len(todo):
            say(f"  Judge-coding {len(todo)} responses (these are extra API calls)...")
            client = MockClient(cfg) if mock else ClaudeClient(cfg)
            lock = threading.Lock()

            def judge(r):
                c = concepts.get(r["concept_id"], {"intended_message": ""})
                res = client.call(None, [{"type": "text", "text": judge_prompt(r, c, cfg)}],
                                  max_tokens=1500)
                obj = parse_json_object(res["text"]) or {}
                rec = {"key": r["key"], "score": obj.get("score"),
                       "message_match": obj.get("message_match"),
                       "input_tokens": res["input_tokens"], "output_tokens": res["output_tokens"]}
                with lock:
                    with open(cache_path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec) + "\n")
                return rec

            with ThreadPoolExecutor(max_workers=cfg["max_workers"]) as pool:
                for fut in as_completed([pool.submit(judge, r) for _, r in todo.iterrows()]):
                    try:
                        rec = fut.result()
                        cache[rec["key"]] = rec
                    except Exception as e:  # noqa: BLE001
                        say(f"  judge call failed: {type(e).__name__}: {str(e)[:200]}")
        df["score"] = pd.to_numeric(df["key"].map(lambda k: cache.get(k, {}).get("score")),
                                    errors="coerce")
        df["message_match"] = pd.to_numeric(
            df["key"].map(lambda k: cache.get(k, {}).get("message_match")), errors="coerce")

    df = df[~df["score"].isna()].copy()
    if df.empty:
        fail("No responses could be scored.")

    # ---- summaries ----------------------------------------------------------
    # Average each persona's runs first, so each persona counts once per concept.
    pm = df.groupby(["concept_id", "persona_id", "segment"], as_index=False)["score"].mean()
    summary = []
    for cid, grp in pm.groupby("concept_id"):
        lo, hi = ci95(grp["score"])
        c = concepts.get(cid, {})
        summary.append({
            "concept_id": cid,
            "name": c.get("name", df[df.concept_id == cid]["concept_name"].iloc[0]),
            "personas": grp["persona_id"].nunique(),
            "responses": int((df.concept_id == cid).sum()),
            "mean_score": grp["score"].mean(),
            "ci95_low": lo, "ci95_high": hi,
            "sd_across_personas": grp["score"].std(ddof=1),
            "message_match": df[df.concept_id == cid]["message_match"].mean(),
            "pct_hesitation_none": 100 * df[df.concept_id == cid]["hesitation"]
                .map(no_hesitation).mean(),
            "known_result": c.get("known_result", ""),
        })
    summ = pd.DataFrame(summary).sort_values("mean_score", ascending=False)
    summ.insert(0, "rank", range(1, len(summ) + 1))

    # Paired comparison of every concept against the leader (same personas).
    leader = summ.iloc[0]["concept_id"]
    wide = pm.pivot_table(index="persona_id", columns="concept_id", values="score")
    pairs = []
    for cid in summ["concept_id"].iloc[1:]:
        d = (wide[leader] - wide[cid]).dropna()
        lo, hi = ci95(d)
        pairs.append({"comparison": f"{leader} vs {cid}", "personas": len(d),
                      "mean_difference": d.mean(), "ci95_low": lo, "ci95_high": hi,
                      "separated": "yes" if (not math.isnan(lo) and lo > 0) else "no"})
    pairs_df = pd.DataFrame(pairs)

    seg = pm.pivot_table(index="segment", columns="concept_id", values="score", aggfunc="mean")
    seg_n = pm.groupby("segment")["persona_id"].nunique()
    seg.insert(0, "personas", seg_n)

    per_run = df.groupby(["run", "concept_id"])["score"].mean().unstack("concept_id")
    per_run.index = per_run.index.astype(int)
    # A tie for first lists every tied concept ("C1/C3"), so a tie never reads as a stable leader.
    winners = per_run.apply(lambda row: "/".join(row.index[np.isclose(row, row.max())]), axis=1)
    run_rank_corr = []
    overall = per_run.mean()
    for r, vals in per_run.iterrows():
        if len(vals.dropna()) >= 3:
            run_rank_corr.append(vals.rank().corr(overall.rank()))

    # ---- files --------------------------------------------------------------
    keep_cols = [c for c in ["key", "persona_id", "segment", "concept_id", "concept_name", "run",
                             "score", "p1", "p2", "p3", "p4", "p5", "message_match", "reaction",
                             "likelihood", "takeaway", "hesitation", "parse_error", "stop_reason",
                             "input_tokens", "output_tokens"] if c in df.columns]
    df[keep_cols].to_csv(out / "scored_responses.csv", index=False, encoding="utf-8-sig")
    summ.round(3).to_csv(out / "summary_by_concept.csv", index=False, encoding="utf-8-sig")
    seg.round(3).to_csv(out / "summary_by_segment.csv", encoding="utf-8-sig")
    if len(pairs_df):
        pairs_df.round(3).to_csv(out / "comparisons_vs_leader.csv", index=False, encoding="utf-8-sig")

    # Verbatims
    rng = random.Random(7)
    vb = [f"# Verbatims - {out.name}\n",
          "Synthetic responses generated by an AI model. Not quotes from real people. "
          "Do not present them as patient or consumer quotes.\n"]
    for cid in summ["concept_id"]:
        g = df[df.concept_id == cid].sort_values("score")
        vb.append(f"\n## {cid} - {concepts.get(cid, {}).get('name', '')}\n")
        vb.append("### Lowest-scoring reactions\n")
        for _, r in g.head(3).iterrows():
            vb.append(f"- **{r['persona_id']} ({r['segment']}), score {r['score']:.2f}:** "
                      f"{r['reaction']}  \n  *Likelihood:* {r['likelihood']}")
        vb.append("\n### Highest-scoring reactions\n")
        for _, r in g.tail(3).iloc[::-1].iterrows():
            vb.append(f"- **{r['persona_id']} ({r['segment']}), score {r['score']:.2f}:** "
                      f"{r['reaction']}  \n  *Likelihood:* {r['likelihood']}")
        vb.append("\n### Random sample of takeaways (what they think the ad says)\n")
        for _, r in g.sample(min(6, len(g)), random_state=rng.randint(0, 9999)).iterrows():
            vb.append(f"- {r['persona_id']}: {r['takeaway']}")
        vb.append("\n### Hesitations (excluding 'nothing')\n")
        hes = g[~g["hesitation"].map(no_hesitation)]
        for _, r in hes.sample(min(8, len(hes)), random_state=1).iterrows() if len(hes) else []:
            vb.append(f"- {r['persona_id']} ({r['segment']}): {r['hesitation']}")
    (out / "verbatims.md").write_text("\n".join(vb), encoding="utf-8")

    # Tokens / cost
    tin = int(df["input_tokens"].sum())
    tout = int(df["output_tokens"].sum())
    judge_path = out / "judge_scores.jsonl"
    if cfg["scorer"] == "judge" and judge_path.exists():
        jr = load_jsonl(judge_path)
        tin += sum(r.get("input_tokens", 0) or 0 for r in jr)
        tout += sum(r.get("output_tokens", 0) or 0 for r in jr)
    total_expected = None
    try:
        pp = read_csv(P["inputs"] / Path(manifest["personas_file"]).name)
        total_expected = len(pp[pp["persona_id"].str.strip() != ""]) * len(concepts) * cfg["runs_per_pair"]
    except Exception:  # noqa: BLE001
        pass
    cost_lines = [f"- Responses collected: {len(df)}"
                  + (f" of {total_expected} planned" if total_expected else ""),
                  f"- Tokens used so far: {tin:,} input, {tout:,} output "
                  "(output includes the model's internal thinking, which is billed)"]
    pin, pout = cfg.get("price_per_million_input_tokens"), cfg.get("price_per_million_output_tokens")
    if not mock and pin is not None and pout is not None and len(df):
        spent = tin / 1e6 * pin + tout / 1e6 * pout
        cost_lines.append(f"- Estimated spend so far: ${spent:,.2f} at ${pin}/${pout} per million "
                          "tokens (prices from config.json - verify on Anthropic's pricing page)")
        if total_expected and total_expected > len(df):
            proj = spent / len(df) * total_expected
            cost_lines.append(f"- Projected cost of the full run: about ${proj:,.2f}")

    # Report
    is_ssr = cfg["scorer"] == "ssr"
    disp = summ.copy()
    for col in ("mean_score", "ci95_low", "ci95_high", "sd_across_personas"):
        disp[col] = disp[col].map(fmt)
    disp["message_match"] = disp["message_match"].map(lambda x: fmt(x, 2))
    disp["pct_hesitation_none"] = disp["pct_hesitation_none"].map(lambda x: f"{x:.0f}%")
    disp = disp.rename(columns={"mean_score": "score (1-5)", "ci95_low": "95% low",
                                "ci95_high": "95% high", "sd_across_personas": "SD",
                                "pct_hesitation_none": "no hesitation"})
    if not disp["known_result"].astype(str).str.strip().any():
        disp = disp.drop(columns=["known_result"])
    if disp["message_match"].eq("").all():
        disp = disp.drop(columns=["message_match"])

    lines = [
        f"# Synthetic concept screen - {out.name}",
        f"Generated {datetime.now():%Y-%m-%d %H:%M}. Model: {cfg['model']} "
        f"(effort: {cfg.get('effort') or 'default'}). Scorer: {cfg['scorer']}."
        + (" **MOCK DATA - NOT REAL RESULTS.**" if mock else ""),
        "",
        "> **What this is:** AI-generated reactions from synthetic personas, used to screen "
        "concepts before research with real people. It is directional. It is not consumer "
        "or patient research and should not be described as such.",
        "",
        "## 1. Concept ranking",
        "",
        md_table(disp),
        "",
        "*score* = average likelihood on a 1-5 scale (each persona's runs averaged first). "
        + ("With SSR, scores are compressed toward the middle of the scale by design, so "
           "compare concepts with each other rather than reading the number on its own. "
           if is_ssr else
           "Judge scores are a second AI's coding of the answer, so they inherit that "
           "model's biases. ")
        + "*95% low/high* reflects how consistent the synthetic panel was, not "
          "uncertainty about real people. *SD* = spread across personas; very small values "
          "mean the panel barely disagrees, which is a known weakness of synthetic respondents."
        + (" *message_match* = cosine similarity between each stated takeaway and the intended "
           "message (higher = closer; compare across concepts only)." if is_ssr else
           " *message_match* = share of takeaways the judge coded as matching the intended "
           "message (0-1)."),
        "",
        "## 2. Is the leader actually ahead?",
        "",
        (md_table(pairs_df.assign(**{c: pairs_df[c].map(fmt) for c in
                                     ("mean_difference", "ci95_low", "ci95_high")}))
         if len(pairs_df) else "Only one concept."),
        "",
        "Paired by persona. *separated = yes* means the leader beat that concept consistently "
        "across this synthetic panel. *no* means treat them as tied for screening purposes.",
        "",
        "## 3. Stability across repeat runs",
        "",
        md_table(per_run.round(2).rename(index=lambda i: f"run {i}").rename_axis("run")
                 .reset_index()),
        "",
        f"Top concept by run: {', '.join(f'run {r}: {w}' for r, w in winners.items())}. "
        + ("Same leader in every run." if winners.nunique() == 1 else
           "**The leader changes between runs - treat the ranking as unstable.**")
        + (f" Rank agreement of each run with the overall ranking (Spearman): "
           f"{', '.join(fmt(x) for x in run_rank_corr)}." if run_rank_corr else ""),
        "",
        "## 4. By segment",
        "",
        md_table(seg.round(2).reset_index()),
        "",
        "Segments with only a few personas are anecdotes, not results.",
        "",
        "## 5. Data quality",
        "",
        f"- Responses that needed fallback parsing (model didn't return clean JSON): "
        f"{int(df['parse_error'].sum())}",
        f"- Responses cut off by the max_tokens limit: "
        f"{int((df['stop_reason'] == 'max_tokens').sum())}",
        f"- Failed requests logged in errors.jsonl: {len(load_jsonl(P['errors']))}",
        *cost_lines,
        "",
        "## 6. Before you share this",
        "",
        "- Read verbatims.md. If reactions sound generic, overly positive, or all alike, "
        "the scores are not trustworthy.",
        "- Did the calibration concepts (known_result) land where they should? If not, "
        "do not rely on the ranking.",
        "- Use the hesitations and takeaways to write focus group probes.",
        "",
        "Files: scored_responses.csv (every response), summary_by_concept.csv, "
        "summary_by_segment.csv, comparisons_vs_leader.csv, verbatims.md.",
    ]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")

    quality = [
        f"Responses that needed fallback parsing: {int(df['parse_error'].sum())}",
        f"Responses cut off by max_tokens: {int((df['stop_reason'] == 'max_tokens').sum())}",
        f"Failed requests logged: {len(load_jsonl(P['errors']))}",
        *[c.lstrip("- ") for c in cost_lines],
    ]
    write_html_report(out / "report.html", title=args.title or f"Concept screen: {out.name}",
                      cfg=cfg, mock=mock, summ=summ, pairs_df=pairs_df, per_run=per_run,
                      winners=winners, seg=seg, df=df, concepts=concepts, quality=quality,
                      no_hesitation=no_hesitation)

    say("\nRANKING")
    say(summ[["rank", "concept_id", "name", "mean_score", "ci95_low", "ci95_high",
              "sd_across_personas"]].round(2).to_string(index=False))
    if len(pairs_df):
        say("\nLEADER VS OTHERS")
        say(pairs_df.round(2).to_string(index=False))
    say("\n" + "\n".join(cost_lines))
    say(f"\nWrote report.html, report.md, verbatims.md and CSV files to: {out}")


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Screen campaign concepts with synthetic personas.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, helptext in (("check", "Validate inputs and show the exact prompt"),
                           ("run", "Collect synthetic responses"),
                           ("report", "Score responses and write the report")):
        sp = sub.add_parser(name, help=helptext)
        sp.add_argument("--out", required=True, help="Results folder, e.g. results/pilot1")
        if name != "report":
            sp.add_argument("--personas", default=str(EXAMPLE / "personas.csv"))
            sp.add_argument("--concepts", default=str(EXAMPLE / "concepts.csv"))
            sp.add_argument("--config", default=str(EXAMPLE / "config.json"))
        else:
            sp.add_argument("--config", default=None,
                            help="Re-score with this config (default: the one saved with the run)")
            sp.add_argument("--title", default=None, help="Title for report.html")
        if name in ("run", "report"):
            sp.add_argument("--mock", action="store_true",
                            help="Fake responses, no API calls, no cost (for testing)")
        if name == "run":
            sp.add_argument("--limit", type=int, default=0,
                            help="Only make this many requests (for a cheap pilot)")
            sp.add_argument("--force", action="store_true",
                            help="Allow changed inputs in an existing results folder")
    args = ap.parse_args()
    {"check": cmd_check, "run": cmd_run, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    main()
