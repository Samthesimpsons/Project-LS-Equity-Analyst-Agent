# The Fifth Person: 3 AI prompts for stock research

Source: The Fifth Person, "3 AI Prompts" (PDF, 2026). The PDF is copyrighted, so this repository keeps only this summary.

## The 3 prompts, in short

1. **Why the price fell.** Find the root cause of a fall since a given year, and when it began. Classify the cause: company-specific, industry, macro, competitive, or valuation.
2. **The business model.** Find what the company sells, to whom, and how it makes money. Cover the segments, the recurring revenue, the capital need, and the operating metrics to watch.
3. **Risks to revenue growth.** For each risk, find the exposed segments and the severity. Say if the risk is temporary, cyclical, or structural, and compare it with the competitors. Rank the risks by likelihood and impact, and name the warning metrics.

## What the workflow took

| Idea | Where |
|---|---|
| Root cause and type of a price fall | `rules.md` §6 (`variant_view`) and `bear-analyst.md` step 2 |
| How the company makes money, and its driver metrics | `equity-analyst.md` step 3 |
| A kill criterion on a quarterly driver metric | `rules.md` §6 (`kill_criteria`) |
| Temporary, cyclical, or structural risk; competitor comparison; warning metric | `bear-analyst.md` rules |
| Likelihood and impact | The severity scale in `bear-analyst.md` rules `[inferred]` |

## What the workflow did not take

- A separate report for each prompt. The agents put the results into `inputs.json` and `bear.json`, and the run writes one report.
- A field for the risk type in `bear.json`. The type is in the point text. A schema field is a possible next step.
- A business-model section in the report. The analyst uses the research for the business type, the moat, and the kill criteria.
