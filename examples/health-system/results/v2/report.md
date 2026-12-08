# Synthetic concept screen - v2
Generated 2026-12-01 20:13. Model: claude-sonnet-5-5 (effort: low). Scorer: judge.

> **What this is:** AI-generated reactions from synthetic personas, used to screen concepts before research with real people. It is directional. It is not consumer or patient research and should not be described as such.

## 1. Concept ranking

| rank | concept_id | name | personas | responses | score (1-5) | 95% low | 95% high | SD | message_match | no hesitation |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | C1 | Close to Home | 40 | 120 | 2.19 | 2.09 | 2.29 | 0.33 | 1.00 | 0% |
| 2 | C2 | Your Whole Family | 40 | 120 | 2.12 | 1.98 | 2.26 | 0.45 | 0.97 | 0% |
| 3 | C3 | Where Medicine Is Going | 40 | 120 | 2.10 | 1.98 | 2.22 | 0.40 | 0.98 | 0% |
| 4 | C4 | Excellence (deliberately generic) | 40 | 120 | 1.96 | 1.84 | 2.08 | 0.39 | 0.91 | 0% |

*score* = average likelihood on a 1-5 scale (each persona's runs averaged first). Judge scores are a second AI's coding of the answer, so they inherit that model's biases. *95% low/high* reflects how consistent the synthetic panel was, not uncertainty about real people. *SD* = spread across personas; very small values mean the panel barely disagrees, which is a known weakness of synthetic respondents. *message_match* = share of takeaways the judge coded as matching the intended message (0-1).

## 2. Is the leader actually ahead?

| comparison | personas | mean_difference | ci95_low | ci95_high | separated |
|---|---|---|---|---|---|
| C1 vs C2 | 40 | 0.08 | -0.07 | 0.22 | no |
| C1 vs C3 | 40 | 0.09 | -0.06 | 0.25 | no |
| C1 vs C4 | 40 | 0.23 | 0.09 | 0.37 | yes |

Paired by persona. *separated = yes* means the leader beat that concept consistently across this synthetic panel. *no* means treat them as tied for screening purposes.

## 3. Stability across repeat runs

| run | C1 | C2 | C3 | C4 |
|---|---|---|---|---|
| run 1 | 2.12 | 2.08 | 2.05 | 1.92 |
| run 2 | 2.2 | 2.15 | 2.2 | 1.98 |
| run 3 | 2.25 | 2.12 | 2.05 | 1.98 |

Top concept by run: run 1: C1, run 2: C1/C3, run 3: C1. **The leader changes between runs - treat the ranking as unstable.** Rank agreement of each run with the overall ranking (Spearman): 1.00, 0.63, 1.00.

## 4. By segment

| segment | personas | C1 | C2 | C3 | C4 |
|---|---|---|---|---|---|
| Midlife caregivers | 10 | 2.1 | 2.17 | 2.13 | 1.83 |
| Older adults | 10 | 2.17 | 2.0 | 2.23 | 1.97 |
| Rural residents | 10 | 2.27 | 2.03 | 1.9 | 1.87 |
| Young families | 10 | 2.23 | 2.27 | 2.13 | 2.17 |

Segments with only a few personas are anecdotes, not results.

## 5. Data quality

- Responses that needed fallback parsing (model didn't return clean JSON): 0
- Responses cut off by the max_tokens limit: 0
- Failed requests logged in errors.jsonl: 0
- Responses collected: 480 of 480 planned
- Tokens used so far: 559,778 input, 180,452 output (output includes the model's internal thinking, which is billed)
- Estimated spend so far: $2.92 at $2/$10 per million tokens (prices from config.json - verify on Anthropic's pricing page)

## 6. Before you share this

- Read verbatims.md. If reactions sound generic, overly positive, or all alike, the scores are not trustworthy.
- Did the calibration concepts (known_result) land where they should? If not, do not rely on the ranking.
- Use the hesitations and takeaways to write focus group probes.

Files: scored_responses.csv (every response), summary_by_concept.csv, summary_by_segment.csv, comparisons_vs_leader.csv, verbatims.md.