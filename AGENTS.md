# AGENTS.md

Guidance for coding agents working in this trade-data repository. Keep this file short; prefer repo-specific rules over generic advice.

## Operating Style

- State assumptions before changing code when the request is ambiguous.
- Make the smallest change that satisfies the request. Avoid speculative features, broad refactors, or new abstractions for one-off scripts.
- Touch only files connected to the task. Mention unrelated cleanup opportunities instead of doing them.
- Match the existing Python/pandas style unless there is a clear correctness reason to change it.
- Define a concrete verification step before implementation, then run it when practical.

## Token Discipline

- Use `rg`, `rg --files`, `head`, targeted `sed`, and small pandas summaries before opening large files.
- Do not paste large CSV, Excel, or minified-JS contents into responses. Report shapes, columns, sample rows, and exact file paths instead.
- For large workbooks, inspect sheet names and column headers first; read full sheets only when needed.
- Prefer one focused script/check per question over broad repository scans after the relevant files are known.
- Keep final responses brief: changed files, key findings, verification, and blockers.

## Trade Data Workflow

- Raw DataWeb exports live in `hts_raw_data/*.xlsx`.
- DataWeb workbook tabs usually include `Customs Value`, `First Unit of Quantity`, `Second Unit of Quantity`, `Landed Duty-Paid Value`, `Dutiable Value`, `Calculated Duties`, `Import Charges`, and `CIF Import Value`.
- Analysis-ready rows should be keyed by `HTS`, `description`, `country`, and `year`; metrics should be merged horizontally on those keys, not stacked as separate rows.
- Preserve HTS codes as strings. Normalize only formatting artifacts such as trailing `.0`; do not drop leading zeros.
- Compute `$/unit` as a weighted metric: aggregate `Customs Value` and `First Unit` first, then divide. Do not average precomputed unit prices directly.
- When plotting, verify country/year/HTS filters against the source CSV before assuming the chart is wrong.

## DataWeb API Notes

- The current frontend uses `https://datawebws.usitc.gov/dataweb/api/v2` as the service base.
- The report endpoint exposed by the frontend is `/report2/runReport`; Excel export endpoints include `/report2/dataExport`.
- Browser requests include cache-control headers, an `X-XSRF-TOKEN` cookie value, credentials, and `Authorization: Bearer <token>` when a DataWeb token cookie exists.
- Some metadata GET endpoints are public, but report/query POSTs may be blocked without a valid browser/API session.
- Do not commit API tokens. Read secrets from environment variables or an ignored local config.

## Verification

- For merge changes, verify row counts, key uniqueness, null rates by metric, and a spot check against one source workbook.
- For plotting changes, verify the Dash callback with a small filtered dataset before testing the full master CSV.
- For API changes, test a single HTS code and one year before running large batches.
