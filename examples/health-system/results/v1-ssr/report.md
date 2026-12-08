# Synthetic concept screen - v1-ssr
Generated 2026-12-01 20:13. Model: claude-sonnet-5-5 (effort: low). Scorer: ssr.

> **What this is:** AI-generated reactions from synthetic personas, used to screen concepts before research with real people. It is directional. It is not consumer or patient research and should not be described as such.

## 1. Concept ranking

| rank | concept_id | name | personas | responses | score (1-5) | 95% low | 95% high | SD | message_match | no hesitation |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | C1 | Close to Home | 20 | 60 | 3.16 | 3.05 | 3.27 | 0.26 | 0.75 | 0% |
| 2 | C4 | Excellence (deliberately generic) | 20 | 60 | 3.15 | 3.06 | 3.24 | 0.20 | 0.68 | 0% |
| 3 | C3 | Where Medicine Is Going | 20 | 60 | 3.14 | 3.04 | 3.23 | 0.22 | 0.63 | 0% |
| 4 | C2 | Your Whole Family | 20 | 60 | 3.04 | 2.97 | 3.11 | 0.17 | 0.59 | 0% |

*score* = average likelihood on a 1-5 scale (each persona's runs averaged first). With SSR, scores are compressed toward the middle of the scale by design, so compare concepts with each other rather than reading the number on its own. *95% low/high* reflects how consistent the synthetic panel was, not uncertainty about real people. *SD* = spread across personas; very small values mean the panel barely disagrees, which is a known weakness of synthetic respondents. *message_match* = cosine similarity between each stated takeaway and the intended message (higher = closer; compare across concepts only).

## 2. Is the leader actually ahead?

| comparison | personas | mean_difference | ci95_low | ci95_high | separated |
|---|---|---|---|---|---|
| C1 vs C4 | 20 | 0.01 | -0.11 | 0.13 | no |
| C1 vs C3 | 20 | 0.03 | -0.11 | 0.16 | no |
| C1 vs C2 | 20 | 0.12 | 0.03 | 0.21 | yes |

Paired by persona. *separated = yes* means the leader beat that concept consistently across this synthetic panel. *no* means treat them as tied for screening purposes.

## 3. Stability across repeat runs

| run | C1 | C2 | C3 | C4 |
|---|---|---|---|---|
| run 1 | 3.18 | 3.09 | 3.13 | 3.14 |
| run 2 | 3.15 | 3.02 | 3.14 | 3.11 |
| run 3 | 3.15 | 3.01 | 3.14 | 3.19 |

Top concept by run: run 1: C1, run 2: C1, run 3: C4. **The leader changes between runs - treat the ranking as unstable.** Rank agreement of each run with the overall ranking (Spearman): 1.00, 0.80, 0.80.

## 4. By segment

| segment | personas | C1 | C2 | C3 | C4 |
|---|---|---|---|---|---|
| Midlife caregivers | 5 | 3.3 | 3.05 | 3.12 | 3.16 |
| Older adults | 5 | 3.25 | 3.02 | 3.31 | 3.18 |
| Rural residents | 5 | 3.03 | 3.01 | 2.99 | 3.13 |
| Young families | 5 | 3.07 | 3.08 | 3.12 | 3.13 |

Segments with only a few personas are anecdotes, not results.

## 5. Data quality

- Responses that needed fallback parsing (model didn't return clean JSON): 0
- Responses cut off by the max_tokens limit: 0
- Failed requests logged in errors.jsonl: 0
- Responses collected: 240 of 240 planned
- Tokens used so far: 142,560 input, 85,499 output (output includes the model's internal thinking, which is billed)
- Estimated spend so far: $1.14 at $2/$10 per million tokens (prices from config.json - verify on Anthropic's pricing page)

## 6. Before you share this

- Read verbatims.md. If reactions sound generic, overly positive, or all alike, the scores are not trustworthy.
- Did the calibration concepts (known_result) land where they should? If not, do not rely on the ranking.
- Use the hesitations and takeaways to write focus group probes.

Files: scored_responses.csv (every response), summary_by_concept.csv, summary_by_segment.csv, comparisons_vs_leader.csv, verbatims.md.