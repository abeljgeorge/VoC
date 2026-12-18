# 4. Data sources

## 4.1 Scope

Public data only, **American Express**, **US + UK + India**, **2024–2026** (D-080, D-092).
Each source has a connector in `voc/connectors/` (network, run by
`voc.collect`) and a loader (offline, run by stage 0). A new company or domain
reuses these connectors with different search terms / app ids in its pack, or
adds a new connector.

## 4.2 Amex card-disputes pack — public data

Collected with `py -m voc.collect --domain card_disputes` on 17 Dec 2026 into
`raw/` (git-ignored; rebuildable). Window applied in stage 0:
**2024-01-01 to 2026-12-31** (D-010).

### UK Financial Ombudsman Service (FOS) final decisions — weight 1.0

| | |
|---|---|
| What | Published final decisions on complaints against **American Express Services Europe Limited**. Each decision states the customer's complaint, what happened, and the ombudsman's decision (upheld / not upheld). Customers are anonymised by the publisher ("Mr B"). |
| How collected | Public search `…/decisions/search?Keyword="American Express <query>"&Sort=date`, queries chargeback / section 75 / dispute / fraud (D-017). Business-name filtering is behind a reCAPTCHA and is **not** circumvented (D-015). Results kept only if the listed business is Amex (D-018). PDFs downloaded from `…/decision/<DRN>.pdf`, text extracted with pypdf, saved under `raw/fos/american_express/txt/`, metadata in `index.json` (DRN, date, business, outcome, sector, matching queries). |
| What the model sees | Only the customer's side: "The complaint" + "What happened", up to the ombudsman's findings, reflowed, max 6,000 chars (D-019, D-047). |
| Filter | Kept only if the story mentions chargeback / section 75 / dispute / unauthorised / fraud / scam / not recognised / refund / temporary credit / merchant. |
| Numbers | 184 decisions indexed → **165 relevant**, dated **30 Sep 2024 – 30 Oct 2026**; **131 not upheld, 34 upheld**. Text length: median 2,329 chars, middle half 1,733–3,200. |
| Item id | `fos_<DRN>`, market UK, URL to the PDF. |

### US Consumer Financial Protection Bureau (CFPB) complaint database — weight 0.6

| | |
|---|---|
| What | Structured complaint records: date, product, sub-product, issue, sub-issue, company response, timeliness, state. |
| Important limit | **Complaint narratives are no longer published** (no narrative column in the API or bulk CSV as of Dec 2026). So CFPB is counted in code only and never sent to a model (D-022). |
| How collected | CSV export from the public API for company "AMERICAN EXPRESS COMPANY", credit-card products, issues: problem with a purchase on your statement, billing disputes, identity theft/fraud, fraud alerts/security freezes, unauthorised transactions (D-023). Python's default User-Agent (D-021). Saved to `raw/cfpb/american_express_company.csv`. |
| Numbers (in window) | **4,297 complaints**: 2024 = 833, 2025 = 1,270, 2026 = 2,194 (to mid-Dec). 82.6% "isn't resolving a dispute about a purchase", 14.7% "charged for something you did not purchase". Closed: 71.1% with explanation, 26.6% with monetary relief, 2.3% non-monetary relief. |
| Caveat | The year-on-year rise is not normalised for total CFPB volume or Amex's customer base. |

### Apple App Store reviews (US + UK + India) — weight 0.3

| | |
|---|---|
| What | Reviews of the Amex app: US app id 362348516, UK app id 399021772, **India app id 984568659** ("Amex India", ~120k ratings). |
| How collected | Public RSS feed, 10 pages per market; merged into `raw/appstore/<app>_<cc>.json` so older reviews accumulate across runs (the feed only shows the latest ~500) (D-024). |
| Filter | Kept if the review mentions dispute / chargeback / fraud / unauthorised / scam / refund / didn't make/recognise/authorise. |
| Numbers | **31 relevant reviews** (14 UK, 12 US, 5 India), all from 2026. Some review texts are cut off in the feed. |
| India caveat | Apple's India feed currently returns only ~50 recent reviews (Oct–Dec 2026; other pages empty in every format), and all 5 relevant ones are about **reward points being forfeited** in Nov 2026, not disputes. The collector tolerates empty pages (D-095) and accumulates across runs. |

### Google Play reviews (US + UK + India) — weight 0.3

| | |
|---|---|
| What | Reviews of the Amex Android apps: `com.americanexpress.android.acctsvcs.us` / `.uk` / `.in` (the case study cites the US and India pages). |
| How collected | Unofficial `google-play-scraper` (Google has no public feed; user decision D-097). Newest first, batches of 200, 3 s apart, back to 2024-01-01, max 6,000 per app; merged into `raw/playstore/<package>_<cc>.json`. Reviewer names and Amex replies are not stored. |
| Filter | Same relevance filter as the App Store. |
| Numbers | Collected 18 Dec: 8,600 reviews (US 3,600, UK 2,800, India 2,200), back to Dec 2023 / Sep 2023. **134 relevant in the window: US 95, India 21, UK 18**; median 212 characters. |

### Amex India annual complaint disclosures (India) — statistics only

| | |
|---|---|
| What | RBI requires every bank in India to publish an annual *Complaints Analysis*. American Express Banking Corp. publishes it as a PDF per financial year (April–March). |
| Collected | FY2023-24, FY2024-25, FY2025-26 from americanexpress.com/in (`voc/connectors/bank_disclosure.py`), 18 Dec 2026. |
| Stored | `public_complaint_stats`: complaints received / disposed / open, RBI Ombudsman escalations and how they ended, **top 5 complaint categories**, top grounds. 54 rows. Shown in the report; never sent to a model. |
| Checks | Parser fails loudly on any missing figure; grounds must sum to total received (they do, all 3 years). |
| Headline | **"Card Member Disputes" is the #1 category every year:** 14,165 (26%) in FY23-24, 19,392 (27%) in FY24-25, 17,549 (25%) in FY25-26. RBI Ombudsman cases: 325 → 303 → 571. |
| Caveat | Category labels come out of the PDF chart unordered; they are paired with the numbers by position (verified visually against the chart for FY24-25). Financial years don't align with the calendar window: FY23-24 covers Apr 2023–Mar 2024. |

### Planned / not used

| Source | Status | Reason |
|---|---|---|
| Reddit (US + UK; r/amexindia for India) | deferred (D-016) | needs API credentials |
| consumercomplaints.in (cited by the case study) | not used (D-092) | only 187 Amex India complaints ever, page last updated May 2024, so almost none fall in the window; posts carry full names, addresses and employee IDs; site terms forbid collecting information about others without consent |
| Indian consumer-court orders (Indian Kanoon) | not used (D-092) | only 1 Amex consumer case since 2024, so not worth a connector (it also sells a paid API, and its member terms bar bulk scraping) |
| Trustpilot, social media | not used | terms of use vary |

## 4.3 What the data can and cannot say

- **Self-selected sample.** People who complain publicly are not representative.
  Reports show *share of analysed items* and evidence-weighted priority, never
  prevalence across Amex customers (D-051).
- **Ombudsman decisions are late-stage.** They start after a dispute was
  already raised and escalated, so the early journey stages (`choose_channel`,
  `pick_reason`) and transaction clarity are under-represented. App reviews and
  Reddit are needed for those.
- **The ombudsman sided with Amex in 79% of decisions.** Pain points from
  not-upheld cases are failures the *customer felt*, not proven failures.
- **US text is thin** (12 reviews); US analysis leans on CFPB counts, UK
  analysis on FOS text.

## 4.4 Privacy and ethics

- Public data only; FOS decisions are anonymised by the publisher.
- Stage 1 redacts emails, phone numbers and card numbers (regex; Presidio not
  installed — names are not redacted by code).
- `raw/` and databases are git-ignored and not published. The committed
  golden sheet contains public, anonymised decision text and public reviews.
- No captcha or access control is bypassed; requests are rate-limited.
