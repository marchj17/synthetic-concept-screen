# Synthetic Concept Screen

**Pre-screen campaign concepts with an AI persona panel, before you pay for a focus group.**

Each concept is shown to a panel of fictional personas built from audience segments. Every persona writes an open-ended reaction. The tool converts those reactions into comparable scores and produces a report covering:
- which concepts lead
- whether the lead is real or noise
- how segments differ
- whether people understood the intended message

The example in this repo uses **Halderin Health**, a fictional regional health system. The test results below come from real runs saved in [`examples/health-system/results/`](examples/health-system/results/), and the scripts in [`analysis/`](analysis/) reproduce them. All of the scripts run without API calls except the judge row of the scorer check.

![Example report: 40 personas, 4 concepts](docs/report.png)

Open the full reports in your browser: the [40-persona screen](https://marchj17.github.io/synthetic-concept-screen/examples/health-system/results/v2/report.html), the [planted-concept check](https://marchj17.github.io/synthetic-concept-screen/examples/health-system/results/controls/report.html), and the first 20-persona run scored with the [original scorer](https://marchj17.github.io/synthetic-concept-screen/examples/health-system/results/v1-ssr/report.html) and with the [judge](https://marchj17.github.io/synthetic-concept-screen/examples/health-system/results/v1-judge/report.html).

---

## The problem

Concept testing with real people is slow and expensive. By the time a focus group is booked, the creative team has often already put weeks into concepts that a quick gut-check would have eliminated. Marketing teams want a cheap first pass to narrow the field and sharpen what they ask real people.

Asking a chatbot "which ad is best?" doesn't work. Published research shows LLMs are overly positive, too uniform, sensitive to answer order, and biased toward familiar brands (sources below). This project tries to get a usable directional signal anyway, by designing around those failure modes and then testing whether the design holds up.

## How it works

```mermaid
flowchart LR
    A[Personas CSV<br/>segments + profiles] --> C
    B[Concepts CSV<br/>copy and/or images] --> C
    C[Claude API<br/>one persona sees one concept<br/>x3 repeat runs] --> D[Open-ended reaction<br/>gut response, likelihood,<br/>takeaway, hesitation]
    D --> E[Judge scoring<br/>a second Claude call codes<br/>each answer 1-5]
    E --> F[Report<br/>ranking, paired tests,<br/>stability, segments, verbatims]
```

### Design decisions

| Known problem with LLM respondents | What this tool does about it |
|---|---|
| Asking for a 1–5 rating directly produces unrealistic, positive-skewed answers | Personas answer in words. A second Claude call (the judge) then codes each answer on a 1–5 scale. The original method, Semantic Similarity Rating (SSR), adapted from [Maier et al., 2025](https://arxiv.org/abs/2510.08338), is still available but failed this project's scorer check (see below). |
| Answer-order and side-by-side comparison effects | Monadic exposure: every API call shows one persona one concept, so concepts are never compared side by side. |
| Results vary between runs | Each persona sees each concept 3 times. The report shows whether the same leader wins every run. |
| Small gaps look meaningful | Paired comparisons by persona with 95% intervals. Concepts are only called "clearly behind" when the whole interval clears zero. |
| No ground truth | Planted concepts whose correct order is known in advance, plus a `known_result` column for past concepts with real outcomes. If the tool ranks them wrong, ignore the ranking. |
| Big-brand halo | Optional brand blinding swaps the brand name for a neutral description. |
| Too little disagreement | The persona prompt explicitly permits indifference and skepticism. The example panel includes loyal-to-competitor and distrustful personas alongside people actively choosing care. The report surfaces spread (SD) as a warning sign. |
| Scores hide *why* | Every score is traceable to a verbatim. Takeaways are checked against the intended message, and hesitations are pulled out as focus group probes. |

The example includes a deliberately generic concept (C4, "Excellence. Compassion. Innovation."). It is a sanity check: a screen that can't put boilerplate last isn't telling you anything.

## Testing whether it works

I tested the tool in three steps and wrote each prediction down before the run that tested it. The whole project cost about $7.40 in API calls.

### 1. Choosing a scorer

The first full run (20 personas, 240 responses) failed the sanity check: the generic decoy tied for first. The personas had noticed it was generic, but the scorer hadn't. To pick a better scorer, I wrote 10 test answers of known level, two at each point from 1 ("puts me off them") to 5 ("I'm calling them this week to move my care over"), and scored them with each candidate. The test answers don't mention any concept, so choosing a scorer this way can't favor a particular winner.

| Scorer | Rank agreement with true level | Average score at levels 1 → 5 |
|---|---|---|
| SSR, all-MiniLM-L6-v2 (original default) | 0.71 | 2.56, 3.03, 3.05, 3.42, 3.16 |
| SSR, all-mpnet-base-v2 | 0.84 | 2.15, 2.71, 2.97, 3.43, 3.27 |
| SSR, bge-base-en-v1.5 | 0.89 | 1.90, 2.63, 3.08, 3.83, 4.03 |
| Claude judge (new default) | 1.00 | 1, 2, 3, 4, 5 |

MiniLM and mpnet both scored the level-5 answers below the level-4 answers. The judge put all ten in order.

Re-scoring the same 240 responses with the judge put the decoy last in every repeat run:

| Same 240 responses | C1 | C2 | C3 | C4 (decoy) | Decoy vs leader |
|---|---|---|---|---|---|
| Original scorer | 3.16 | 3.04 | 3.14 | 3.15 | tied (+0.01, interval −0.11 to 0.13) |
| Judge | 2.17 | 1.97 | 2.10 | 1.75 | clearly behind (+0.42, interval 0.17 to 0.66) |

### 2. A larger panel

I added 20 personas, for 40 in total and 10 per segment. Thirteen of the new ones are choosing care right now (they just moved, got a new diagnosis, or had their insurance change), and seven are open to switching.

The decoy was still last in every repeat run and clearly behind the leader (C1 2.19 vs. C4 1.96; +0.23, interval 0.09 to 0.37). The three real concepts were tied (C1 2.19, C2 2.12, C3 2.10). C1 came first in runs 1 and 3 and tied with C3 in run 2, and it was not clearly ahead of C2 or C3 overall.

My prediction for this step failed. I expected the people actively choosing care to separate the concepts more. Their scores were higher overall, but the gap between their best and worst concept was 0.21, against 0.33 for the original 20, and they rated the generic ad the same as C3 (2.15).

The original 20 personas, scored in two independent runs, gave nearly identical concept averages (C1 2.17 → 2.12, C2 1.97 → 1.95, C3 2.10 → 2.08, C4 1.75 → 1.78), and their persona × concept scores correlated at 0.82.

### 3. Planted concepts

I wrote three concepts whose place was obvious in advance, reused the generic C4, and predicted the order strong > generic > jargon > scolding.

| Concept | Score | Takeaway matched intended message |
|---|---|---|
| K1 strong: "See a doctor this week, not next month." | 2.62 | 0.97 |
| C4 generic: "Excellence. Compassion. Innovation." | 1.99 | 0.88 |
| K2 confusing: "Reimagining the care continuum." | 1.63 | 0.30 |
| K3 off-putting: "Still putting off that checkup? That's on you." | 1.59 | 0.25 |

![Planted-concept check report](docs/controls.png)

The observed order matched the prediction exactly. The strong concept led every run and was clearly ahead of each of the others, and generic was clearly ahead of jargon. Jargon and scolding were tied (+0.04, interval −0.05 to 0.13), so my prediction that scolding would be clearly last only half held. I also predicted that jargon would have the worst message match; scolding did, narrowly. C4 had the same text and personas as in step 2 and scored 1.99 here against 1.96 there.

### What the tests support

On this example, the tool reliably separates good, bland and bad concepts and gives the same answer when re-run. It can't separate competent concepts from each other (C1–C3) or tell kinds of bad apart (jargon vs. scolding). That's enough for a first screen: cut the boilerplate concept, keep the others, and use their hesitations to write focus group questions.

### Limitations

- The judge is the same model that writes the reactions, so it may share their biases.
- I wrote the strong planted concept to answer the concerns the panel raised in step 1 (insurance, wait times, specifics). It shows that the tool rewards what its own personas say they want, which says nothing about how real people would react.
- Nothing here has been checked against real people. Showing these concepts to a small human panel is the obvious next test.
- The panel may be too skeptical. In the 960 responses from steps 2 and 3, no persona said nothing would put them off, average scores sit near 2 out of 5, and the judge did not give a 5 to any of the 1,200 responses it scored.

## What the published evidence supports, and what it doesn't

- **Encouraging.** In a test on 57 personal care product surveys with 9,300 human respondents, SSR-based synthetic responses reached 90% of human test-retest reliability. ([Maier et al., 2025](https://arxiv.org/abs/2510.08338); [Research Live summary](https://www.research-live.com/article/news/study-finds-llms-could-simulate-survey-responses/id/5143836))
- **Cautionary.** Synthetic ratings skewed positive, especially for well-known brands, and were significantly less variable than real responses. ([NIM](https://nim.org/en/publications/detail/leaving-insight-to-digital-twins))
- **Cautionary.** In a study of 167,000+ simulated interviews, all tested models showed answer-order (recency) bias and sensitivity to paraphrasing. ([Rupprecht et al., 2025](https://arxiv.org/abs/2507.07188))
- **Cautionary.** A peer-reviewed study concluded LLMs can't yet replace human subjects for opinion research. ([Machine Bias, *Sociological Methods & Research*](https://researchportal.ip-paris.fr/en/publications/machine-bias-how-do-generative-language-models-answer-opinion-pol/))
- **Not established.** I found no validation study for health-care or health-system advertising. This tool started from the SSR method and now defaults to a different scorer, so the paper's accuracy figures don't transfer.

**Bottom line:** use this to narrow a field of concepts and to write better focus group questions. Don't use it as research findings.

## Quickstart

Requires Python 3.10+.

```bash
git clone <this repo> && cd synthetic-concept-screen
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-minimal.txt                # enough for the default judge scorer
# Optional: pip install -r requirements.txt            # adds sentence-transformers for the SSR scorer

# 1. Free dry run: fake responses, no API key, no cost
python concept_test.py run    --out results/mock --mock
python concept_test.py report --out results/mock

# 2. Real run on the example (needs an Anthropic API key, see below)
python concept_test.py check  --out results/halderin          # validates inputs, prints the exact prompt
python concept_test.py run    --out results/halderin --limit 6 # small pilot
python concept_test.py report --out results/halderin          # shows projected full-run cost
python concept_test.py run    --out results/halderin          # resumes and finishes
python concept_test.py report --out results/halderin --title "Halderin Health concept screen"

# 3. Reproduce this README's numbers from the saved runs (free)
python analysis/compare_panels.py
python analysis/check_controls.py
```

Open `results/halderin/report.html` in a browser.

**API key.** Create a file named `.env` in the project folder containing one line:

```
ANTHROPIC_API_KEY=sk-ant-...
```

`.env` is in `.gitignore`, so it is never committed, and the script loads it automatically. A key set in your environment takes priority over the file. On a Mac, check that TextEdit or Finder didn't save it as `.env.txt`.

**Cost.** Measured on the example at Claude Sonnet 5.5 list prices ($2 / $10 per million input/output tokens, [Anthropic pricing](https://www.anthropic.com/pricing)):

| Run | API calls | Responses | Judge scoring | Total |
|---|---|---|---|---|
| 20 personas × 4 concepts × 3 runs | 240 | $1.14 | $0.32 | about $1.46 |
| 40 personas × 4 concepts × 3 runs | 480 | $2.29 | $0.64 | about $2.92 |

The pilot step prints a projection for your own inputs.

To test your own concepts, see [docs/GUIDE.md](docs/GUIDE.md). It covers input formats, every config setting, how to read the report, and troubleshooting.

## Output

| File | Contents |
|---|---|
| `report.html` | Self-contained visual report. No external files; it works offline and can be shared as one file. |
| `report.md` | The same findings as Markdown |
| `verbatims.md` | Lowest- and highest-scoring reactions, takeaways and hesitations for each concept |
| `scored_responses.csv` | Every response with its score |
| `summary_by_concept.csv`, `summary_by_segment.csv`, `comparisons_vs_leader.csv` | The report tables |
| `judge_scores.jsonl` | Cached judge scores, so re-running `report` costs nothing |

## Project structure

```
concept_test.py               CLI: check / run / report, prompts, scoring, statistics
html_report.py                Self-contained HTML report with hand-built SVG charts
examples/health-system/       Fictional brand: 40 personas in 4 segments, 4 concepts, 4 planted concepts, config
examples/health-system/results/  The real runs behind this README (v1-ssr, v1-judge, v2, controls)
analysis/                     Scripts that reproduce this README's numbers
tests/                        pytest suite: scoring math, parsing, validation, mock pipeline
docs/GUIDE.md                 Full usage guide
```

```bash
python -m pytest        # 20 tests, no API key or network needed
```

## Responsible use

- **Personas must be fictional composites** built from aggregate segment research. Never base one on a real customer or patient.
- **Label the output honestly.** Verbatims are AI-generated. Never present them as consumer or patient quotes.
- **Get approval before using work creative.** Unreleased creative is sent to a third-party API. Get your organization's approval before using real work.
- **Scores don't replace claims review.** Concepts with claims ("best," "first," outcomes, cost) still need normal legal and compliance review.

## Credits

The original scoring method is adapted from Maier et al. (2025), *LLMs Reproduce Human Purchase Intent via Semantic Similarity*. The code was built with Claude Code. MIT licensed.
