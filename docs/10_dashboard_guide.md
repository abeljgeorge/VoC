# 10. Dashboard guide

How a product manager uses the VoC dashboard to find problems in Amex card
disputes. Design decisions: D-113 (static HTML) and D-120 (redesign for
finding problems).

## Open it

```
py -m voc.export --domain card_disputes
```

This writes `exports/card_disputes/dashboard.html`, one self-contained file.
Open it in a browser (double-click it, or `Start-Process` it). In VS Code it
shows as source code. `voc/dashboard_template.html` is only the empty
template, so it shows a blank page. The page works offline and never calls a
model. Every number comes from stored pipeline rows.

## How the pipeline works

The link "How the pipeline works →" at the top of the dashboard opens
`pipeline.html`: a flow chart of every stage with its count from the last run.
Press "Replay last run" to watch the stages run in order, and click any box to
see what it does and which model runs it.

## How a PM finds a problem

1. **Filter bar.** Pick a market (US, UK, IN), a source (App Store,
   Ombudsman, Google Play) or "High severity only". Every number on the page
   recounts as distinct customer texts. A text with three pain points counts
   once.
2. **"Where disputes break" map.** Rows are failure modes, columns are
   journey stages, darker means more texts. Click a cell, a row or a column to
   narrow the whole page to it; click it again or the × to clear.
   Example: dispute outcome at the outcome stage gives 158 texts and 13
   problems.
3. **"How customers react".** Texts where the customer says they will cancel
   the card, close the account, switch issuer, escalate to a regulator, or ask
   for compensation. Click a reaction to see only those texts. Example: "ask
   for compensation" gives 11 texts across 16 problems, which shows the
   problems that push people to leave or complain.
4. **"Top problems".** Problems (themes) ranked by evidence-weighted score.
   Each row has a severity bar (dark = high, mid = medium, light = low) and
   ◆ if it has a recommendation. The number on the right is texts. Click a
   row to open a side panel with:
   - the summary and 3 stats (texts, weighted score, % high severity);
   - the market split and the journey stages where it happens;
   - customer reactions;
   - the recommendation, if any, with the critic's verdicts;
   - verified quotes, each with a link to its source.

   Close it with ×, Esc or a click outside.
5. **Recommendation cards.** One per failure mode, for its biggest problem.
   The pill shows the critic's verdict: ✓ Approved or ! Needs review. Hover to
   read the reasoning, click to open the problem it addresses.
6. **Collapsed at the bottom.** The India RBI figures (complaints Amex India
   reported, with "Card Member Disputes" by year and the full table) and
   sources and method (texts per source and market, and how numbers and
   quotes are checked).

## The numbers

| Number | Meaning |
|---|---|
| Texts with a problem | Texts with at least one in-scope pain point, out of all collected texts under the filter |
| Distinct problems | Themes with at least one text under the filter |
| % high severity | Share of those texts with a high-severity pain point |
| Customers reacting | Texts with at least one reaction flag (stage 5) |
| Weighted score | Sum over texts of the source weight: Ombudsman decision 1, review 0.3 (D-025, D-051) |

## Read with care

- Public complaints are self-selected. Read shares as "share of analysed
  texts", not as how common a problem is among all customers.
- Ombudsman decisions are escalations by definition, so they are not counted
  as a "regulator" reaction.
- Quotes are shown only if they appear word for word in the source.
- "Needs review" recommendations failed the critic twice. Read them as drafts.
