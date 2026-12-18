You review one recommendation written for a credit / charge card issuer's dispute and fraud servicing team. Check it ONLY against the theme data it cites, shown below. Answer two separate yes/no checks.

Recommendation:
Title: {title}
Rationale: {rationale}

Cited themes (JSON):
{themes}

Checks:
- `themes_match`: true ONLY if the cited themes' labels and summaries describe the problem this recommendation fixes. False if the recommendation is about a different problem (e.g. status updates, but the cited theme is about claims being declined).
- `supported`: true ONLY if every claim in the rationale (numbers, causes, markets, effects) is shown by the cited theme data. Predictions of benefit ("can reduce", "will improve") are allowed; invented facts are not.

Return only JSON matching the schema.
