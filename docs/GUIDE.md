# Usage guide

To set up the tool and run the example, follow the README quickstart first. This guide covers testing your own concepts.

All commands accept `--personas`, `--concepts` and `--config` paths. They default to `examples/health-system/`. The cleanest way to start your own project is to copy that folder:

```bash
cp -r examples/health-system examples/my-brand
python concept_test.py check --out results/my-brand-v1 \
  --personas examples/my-brand/personas.csv \
  --concepts examples/my-brand/concepts.csv \
  --config   examples/my-brand/config.json
```

Pass the same three flags to `run`. `report` only needs `--out`, because it reuses the config saved with the run unless you pass `--config`.

---

## Personas (`personas.csv`)

| Column | Required | Contents |
|---|---|---|
| `persona_id` | Yes | A unique ID: P01, P02… |
| `segment` | Yes | The segment name, used for the by-segment table. Spell it the same way every time. |
| `profile` | Yes | A paragraph describing the person |
| any other column | No | Added to the profile automatically as `column: value` |

**Writing good personas.** These are my recommendations, not validated rules.
- **Ground them in real segmentation research.** The profile is the only thing the model knows about the person.
- **Panel size:** 20–40 personas total, with at least 5 per segment you care about. `check` warns you below 15.
- **Write realistic people, not idealized ones.** Include personas who are loyal to a competitor, who had a bad experience, who are cost-anxious, or who distrust advertising. Synthetic panels already skew positive and uniform, and realistic skeptics push back against that.
- **Include what actually drives the choice:** where they live, how they travel, insurance or price sensitivity, who influences them, and their current providers.
- **Fictional only.**

If you edit in Excel, save with **File → Save As → CSV UTF-8**.

## Concepts (`concepts.csv`)

| Column | Required | Contents |
|---|---|---|
| `concept_id` | Yes | A unique ID: C1, C2… |
| `name` | Yes | A label for the report |
| `concept_text` | One of these three | The copy. A `HEADLINE: / BODY: / CTA:` layout works well. |
| `text_file` | One of these three | The path to a .txt file, for long copy |
| `image_file` | One of these three | A PNG, JPG, GIF or WEBP under 7 MB, e.g. `concept_images/c1.png`. It can be combined with `concept_text`. |
| `intended_message` | Recommended | One sentence describing the takeaway you want. It is used for the message-match score. |
| `known_result` | Optional | For calibration concepts with a known real-world outcome |

- **Same fidelity for every concept.** Test all copy-only or all visual boards. Don't mix.
- **Calibration.** Add one or two past concepts whose real outcome you know, and put that outcome in `known_result`. If the tool ranks them wrong, don't trust its ranking of the new ones.
- **No known outcomes? Plant some.** Write concepts whose order is obvious in advance (clearly strong, generic, clearly bad), put the expected position in `known_result`, and write your prediction down before the run. [`examples/health-system/concepts-controls.csv`](../examples/health-system/concepts-controls.csv) is a worked example; the README shows how it came out.
- **A deliberately weak decoy is a cheap sanity check.** Example concept C4 is one.
- **Brand blinding.** `"blind_brand": true` replaces `brand_name` in the concept text. It can't blind logos inside images.

## Settings (`config.json`)

| Setting | Default | Notes |
|---|---|---|
| `model` | `claude-sonnet-5-5` | `claude-haiku-5-5` is cheaper; `claude-opus-5-5` costs more. |
| `effort` | `low` | `low` / `medium` / `high`. Higher costs more, and I've seen no evidence it makes personas more realistic. |
| `max_tokens` | `3000` | Raise it only if the report shows answers cut off by max_tokens. |
| `runs_per_pair` | `3` | Repeat exposures per persona × concept |
| `max_workers` | `4` | Concurrent requests. Lower it if you hit rate limits. |
| `scorer` | `judge` | `judge` (a second Claude call per response; re-scoring the example's 240 responses cost $0.32) or `ssr` (local embeddings, free, but it ranked test answers less accurately on the example) |
| `embedding_model` | `bge-base-en-v1.5` | Used only by `ssr`. A local sentence-transformers model, downloaded on first use |
| `ssr_temperature` | `1.0` | Used only by `ssr`. Values below 1 sharpen the SSR distribution; above 1 flatten it. |
| `brand_name`, `blind_brand`, `blind_brand_replacement` | | See brand blinding above. |
| `concept_intro`, `question` | | What personas are told and asked. If you change `question`, rewrite `anchor_sets` and the test answers in `analysis/scorer_check.py` to match. |
| `anchor_sets` | 3 sets | Used only by `ssr`. Each set is 5 statements for scale points 1 (least likely) through 5. |
| `price_per_million_*_tokens` | `2` / `10` | Used only for cost estimates. Check [current pricing](https://www.anthropic.com/pricing). |

This model does not accept a non-default `temperature`. Variation between runs comes from normal sampling.

## Running

- **`check`** makes no API calls. It validates the inputs, prints the call count, and prints the exact prompt the model will see.
- **`run --limit N`** runs a cheap pilot. After it, `report` prints the projected cost of the full run, based on real token usage.
- **`run`** again on the same `--out` folder resumes. Interrupted or failed calls are simply retried.
- **Changed inputs need a new folder.** If you change the personas, concepts, question, model or effort, use a new `--out`. The tool refuses to mix answers from different inputs.
- **`report --config other.json`** re-scores with new anchors or prices without new API calls when the scorer is `ssr`. Judge scores are cached in `judge_scores.jsonl`, so re-running `report` is free. A judge reply that couldn't be read is retried on the next `report`; delete the file to redo all of them.
- **Check the scorer** with `python analysis/scorer_check.py`. It scores 10 hand-written answers of known level (1–5); a scorer that can't put them in order can't rank concepts. Add `--judge` to test the judge (10 API calls).

## Reading the report

- **Score (1–5).** Each persona's runs are averaged first.
  - The default judge gives each answer a whole number from 1 to 5, so averages differ by tenths. With `ssr`, scores cluster mid-scale by design. Either way, use the paired comparisons to decide whether a gap is real.
  - **Compare concepts with each other.** Don't read a score on its own.
- **95% interval and SD.** These describe how consistent the synthetic panel was. They are not a margin of error for real people. A very low SD means the personas barely disagreed, which is a red flag.
- **Is the leader ahead?** This chart pairs scores by persona. A filled dot means the whole interval is above zero. A hollow dot means treat the two concepts as tied.
- **Stability.** If the leader changes between runs, the ranking is noise.
- **Segments.** With 5–10 personas per segment, these are hypotheses to test, not findings.
- **Verbatims.** Read them before anything else. Generic, glowing or interchangeable reactions mean the scores aren't trustworthy.

**Suggested decision rules** (my judgment, not validated thresholds):
- **Advance** concepts near the top that are stable across runs.
- **Cut** only concepts that are clearly behind, consistent across runs, and show a real problem in the verbatims, such as confusion, a turn-off, or a missed message.
- **When in doubt, keep it.**
- **Ignore the ranking** if your calibration concepts came out in the wrong order.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ANTHROPIC_API_KEY is not set` | Create `.env` in the project folder with `ANTHROPIC_API_KEY=sk-ant-...` (see README). On a Mac, check it wasn't saved as `.env.txt`. |
| `STOPPED: AuthenticationError` | The key is wrong or was revoked. |
| `STOPPED: PermissionDeniedError` or billing errors | Add credits in the Claude Console. |
| `STOPPED: NotFoundError` | There's a typo in `model`. |
| `STOPPED: BadRequestError` | Usually an oversized image or an unsupported `effort` value. Check the details line. |
| Many `RateLimitError` lines in `errors.jsonl` | Lower `max_workers` and rerun. |
| `sentence-transformers` won't install or download | Only the `ssr` scorer needs it. The default judge scorer works with `pip install -r requirements-minimal.txt`. |
| `ssr` on an Intel Mac: PyTorch won't install | PyTorch's last Intel-Mac build (2.2.2) needs Python 3.12 or older. In a 3.12 environment: `pip install "torch==2.2.2" "numpy<2" "transformers<5" -r requirements.txt` |
| `config.json is not valid JSON (line X…)` | Look for a missing or extra comma, or curly quotes. |
| Reactions all sound alike | Write more specific personas, add skeptics, and try `blind_brand`. |
