---
name: workflow-review
description: Manager review of the equity workflow. It checks how the equity-analyst and bear-analyst agents followed the rules in a finished run. It checks how their calls held up since the last run. It proposes the next rule, agent, or engine change. It keeps a backlog in runs/reviews/, so each review follows up the last one. Use for "/workflow-review", "review the analysts", "how is the workflow doing", or after a portfolio review.
argument-hint: "[RUN DATE] [--previous RUN DATE]"
---

# Workflow review

You are the portfolio manager. The `equity-analyst` and `bear-analyst` agents and the `lsea` engine work for you. Find the changes that make the next run better than this one. A review that proposes no change must say why.

## Rules

- The review only reads. It does not change engine files, agent files, or rules. Step 8 changes only the items that the user approves.
- Each number comes from `scripts/review_metrics.py` or from a file in the run folder. Cite the file and the field, for example `MSFT/inputs.json` → `discount_rate`.
- The review files are in `runs/reviews/`. They name the stocks of the account, so they are private portfolio data. Git ignores `runs/`. Never move them out of it.
- Do not show `holdings.json` content: no cost, no quantity, and no account value. The metrics script prints none of them.
- Judge the process and the reasoning, not only the price move. A run has 5 to 10 stocks. Call a price outcome an anecdote, not a hit rate.
- The rules are in `.claude/skills/stock-deep-dive/references/rules.md`. Name the rule (§) of each finding.
- Write the review files with the `technical-writing` skill.

## Steps

1. **Runs.** R is `runs/data/<RUN DATE>`. Without a date, R is the newest folder in `runs/data/` with stock folders. P is the folder of `--previous`, else the newest earlier folder with stock folders. Without P, skip the checks that need P.
2. **Numbers.** Run `uv run python scripts/review_metrics.py R --previous P`. Without P, leave out `--previous`. The script prints a summary, a process table, a table of judgment inputs, and (with P) a change table.
3. **Backlog follow-up.** Read `runs/reviews/backlog.md`, if it exists. For each item with status `open` or `in`:
   - `open`: check `git log --oneline` and the files that the item names. If the change is in, set `in` and the commit.
   - `in`: check the measure of the item in the numbers of step 2. Set `done` when the measure moved. Keep `in` when the run is too old to show it.
   - Set `dropped` with a reason when the item no longer applies.
4. **Process.** For each stock, start from the process table:
   - Numbers without a source (provenance).
   - Kill criteria: each has a number, and a filing or a date to test it (§7).
   - Share issues: `share_issues` is not null (§6).
   - Peers: `peers.json` exists, and the peers have the same business and customers (§2, Peers).
   - Sources: the key facts have primary sources, for example SEC filings or company releases (§6).
   - `variant_view` starts with the expectation (§6).
5. **Judgment.** Read `inputs.json` and `bear.json` of each stock. Use the table of judgment inputs:
   - The method fits the business type (§1).
   - Bear ÷ base growth is near 0.5 (§3). The base growth is at or below the 10-year OCF growth and the guidance (§3).
   - The discount rate and the moat follow the same rules for each stock (§4, §5). A wide moat needs ROIC above the rate.
   - The analyst explains the gap between "price expects" and the growth history (§6).
   - An upside ÷ downside below 1 with HOLD or ADD has a reason.
   - The red team found the largest risk, not only small points.
   - The same evidence gets the same call in different stocks.
   - With P: each base IV change of more than 10% has new evidence in `method_reason` (§3, no tuning). Each moat change and each action change has a cause in the files. The analyst answers the top bear point of P.
6. **One outside question.** Ask one question that a better analyst would ask and that the workflow cannot answer today. Look in the `worklog/` notes for methods that the workflow does not use. Look in `worklog/engine-sources.md` for `[inferred]` values without a test. Look at the limits in the METHOD panel of the report. Propose at most one item from this step.
7. **Write.**
   - `runs/reviews/<R date>.md` has these parts:
     - A summary of 3 to 5 bullets.
     - The numbers of step 2.
     - The findings. Each finding has its evidence and its rule.
     - The backlog follow-up.
     - The new items.
   - `runs/reviews/backlog.md`: one table row per item, with the columns ID, Item, Evidence, Change, Measure, Status, Opened, and Closed. Change names what changes: rules, an agent, the engine, or the data. Measure names a number that the next review can check.
   - Add at most 5 new items. Rank them by their effect on the actions (ADD, EXIT), not by style. A finding without a change and a measure is not an item.
8. **Decide.** Show the summary and the new items. Ask the user with AskUserQuestion (multiSelect) which items to do now. Do each approved item as one unit with the `swe-mode` skill: test, check, and commit by the repo rules. Then set its status to `in` with the commit.
9. **Answer.** Give the summary, the backlog status, and the path of the review file.

## Statuses

| Status | Meaning |
|---|---|
| `open` | Proposed. The change is not in. |
| `in` | The change is in. The next run must show if it works. |
| `done` | A later run shows that the measure moved. |
| `dropped` | Not done. The row gives the reason. |
