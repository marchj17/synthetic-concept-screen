# Synthetic concept screen - controls
Generated 2026-12-01 20:13. Model: claude-sonnet-5-5 (effort: low). Scorer: judge.

> **What this is:** AI-generated reactions from synthetic personas, used to screen concepts before research with real people. It is directional. It is not consumer or patient research and should not be described as such.

## 1. Concept ranking

| rank | concept_id | name | personas | responses | score (1-5) | 95% low | 95% high | SD | message_match | no hesitation | known_result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | K1 | Same-week visits (control: strong) | 40 | 120 | 2.62 | 2.47 | 2.77 | 0.49 | 0.97 | 0% | control: expected 1st |
| 2 | C4 | Excellence (deliberately generic) | 40 | 120 | 1.99 | 1.85 | 2.14 | 0.47 | 0.88 | 0% | control: expected 2nd |
| 3 | K2 | Jargon (control: confusing) | 40 | 120 | 1.63 | 1.52 | 1.75 | 0.37 | 0.30 | 0% | control: expected 3rd |
| 4 | K3 | Scolding (control: off-putting) | 40 | 120 | 1.59 | 1.48 | 1.71 | 0.37 | 0.25 | 0% | control: expected 4th |

*score* = average likelihood on a 1-5 scale (each persona's runs averaged first). Judge scores are a second AI's coding of the answer, so they inherit that model's biases. *95% low/high* reflects how consistent the synthetic panel was, not uncertainty about real people. *SD* = spread across personas; very small values mean the panel barely disagrees, which is a known weakness of synthetic respondents. *message_match* = share of takeaways the judge coded as matching the intended message (0-1).

## 2. Is the leader actually ahead?

| comparison | personas | mean_difference | ci95_low | ci95_high | separated |
|---|---|---|---|---|---|
| K1 vs C4 | 40 | 0.62 | 0.48 | 0.77 | yes |
| K1 vs K2 | 40 | 0.98 | 0.82 | 1.15 | yes |
| K1 vs K3 | 40 | 1.02 | 0.88 | 1.17 | yes |

Paired by persona. *separated = yes* means the leader beat that concept consistently across this synthetic panel. *no* means treat them as tied for screening purposes.

## 3. Stability across repeat runs

| run | C4 | K1 | K2 | K3 |
|---|---|---|---|---|
| run 1 | 1.98 | 2.65 | 1.58 | 1.65 |
| run 2 | 2.0 | 2.68 | 1.72 | 1.58 |
| run 3 | 2.0 | 2.52 | 1.6 | 1.55 |

Top concept by run: run 1: K1, run 2: K1, run 3: K1. Same leader in every run. Rank agreement of each run with the overall ranking (Spearman): 0.80, 1.00, 1.00.

## 4. By segment

| segment | personas | C4 | K1 | K2 | K3 |
|---|---|---|---|---|---|
| Midlife caregivers | 10 | 1.97 | 2.5 | 1.73 | 1.5 |
| Older adults | 10 | 2.0 | 2.47 | 1.57 | 1.53 |
| Rural residents | 10 | 1.9 | 2.7 | 1.47 | 1.57 |
| Young families | 10 | 2.1 | 2.8 | 1.77 | 1.77 |

Segments with only a few personas are anecdotes, not results.

## 5. Data quality

- Responses that needed fallback parsing (model didn't return clean JSON): 0
- Responses cut off by the max_tokens limit: 0
- Failed requests logged in errors.jsonl: 0
- Responses collected: 480 of 480 planned
- Tokens used so far: 564,635 input, 182,065 output (output includes the model's internal thinking, which is billed)
- Estimated spend so far: $2.95 at $2/$10 per million tokens (prices from config.json - verify on Anthropic's pricing page)

## 6. Before you share this

- Read verbatims.md. If reactions sound generic, overly positive, or all alike, the scores are not trustworthy.
- Did the calibration concepts (known_result) land where they should? If not, do not rely on the ranking.
- Use the hesitations and takeaways to write focus group probes.

Files: scored_responses.csv (every response), summary_by_concept.csv, summary_by_segment.csv, comparisons_vs_leader.csv, verbatims.md.