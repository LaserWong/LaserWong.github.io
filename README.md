# LaserWong.github.io

GitHub Pages source for the personal `github-personal` site. This repository now hosts two daily arXiv archives on a shared landing page.

## Included
- `tools/generate_arxiv_daily.py`: original Chinese digest generator
- `tools/generate_arxiv_daily_cornell.py`: Cornell-style English digest generator
- `tools/generate_arxiv_portal.py`: combined runner that updates both archives and the shared home page
- `arxiv_daily_config.json`: configuration for the original digest
- `arxiv_daily_cornell_config.json`: configuration for the Cornell digest
- `run_arxiv_daily.cmd`: local Windows launcher with Python bootstrap
- `run_arxiv_daily.sh`: local macOS / Linux launcher with Python bootstrap
- `requirements.txt`: Python dependency list
- `arxiv_daily/`: original archive output
- `arxiv_daily_cornell/`: Cornell archive output
- `index.html`: shared portal page linking to both archives
- `.github/workflows/daily-update.yml`: GitHub Actions workflow for daily regeneration

## Repository name
Use this exact repository name for the personal Pages site:
- `LaserWong.github.io`

## Local run
- Windows: `run_arxiv_daily.cmd`
- macOS / Linux: `./run_arxiv_daily.sh`

The local launcher now updates both archives and refreshes the shared landing page.

## Summary providers (original Chinese archive)
- The Chinese digest uses [DeepSeek Chat Completions](https://api-docs.deepseek.com/) with `deepseek-flash`, thinking enabled and `high` reasoning effort. The production workflow only passes the DeepSeek credential. OpenAI summaries are disabled by default.
- DeepSeek receives the extracted paper text when available, otherwise the title and abstract. The shared editorial instructions retain the twelve writing principles and ask for three Chinese sentences covering the work, the result and its scientific meaning. The generator renders the JSON response as three numbered lines.
- When DeepSeek is unavailable or fails to produce a summary, the generator labels the existing abstract-based fallback. The paper metadata records the actual provider, model, reasoning effort, evidence basis and extraction status. Each day's `usage.json` reports the request and token counts. Previously generated summaries keep their original attribution.
- The Kim Group generator and abstract display are unchanged.

### Full-paper acquisition
- Try arXiv HTML first, preserving LaTeX math, captions, tables and appendices. If HTML is unavailable, download the PDF and extract text from every page using `pypdf` in a subprocess with a 60-second extraction timeout.
- The models read extracted text, not figure pixels. Scanned PDFs, missing text pages, parse errors, timeouts and unavailable downloads fall back to the abstract. The page shows the actual evidence basis independently from the model/provider.
- Safety limits: 25 MiB per download, 120 PDF pages, 240,000 extracted characters. Oversized documents fall back to the abstract with a recorded reason; no document is silently truncated and called full-text.
- Full-text requests are serial and spaced at least three seconds apart. HTTP 403 or 429 suspends further full-text downloads for the run. Successful text is cached under Git-ignored `.cache/arxiv_fulltext/<date>/`; downloaded paper text is not published in the website JSON or HTML.
- DeepSeek has an 8,192-token output budget including reasoning and a 180-second request timeout. The visible summary targets about 256 tokens.
- After the first paper, up to four summaries run concurrently (`summary_workers`). Full-text downloads remain serialized.
- Use `python tools/generate_arxiv_portal.py --archive original` to refresh only the Chinese archive and shared portal. Manual GitHub Actions runs expose the same `archive` choice; scheduled runs continue updating both archives. Workflow concurrency is serialized to avoid overlapping long runs.

### Local credentials
Set `DEEPSEEK_API_KEY` in the local environment. Keep credentials out of configuration files and source control.

### GitHub Actions credentials
Use the `DEEPSEEK_API_KEY` Actions secret in `LaserWong.github.io`. The browser receives generated summaries only. API usage is billed to the DeepSeek account.

### Tests
Run `python -m unittest discover -s tests -v` for offline routing, error handling, credential loading, and summary-format tests. These tests do not use API credits.
An eligible push with `[check-deepseek]` in the head commit message also runs a live check on one short sample abstract. This check uses API credits and writes no archive files. Scheduled runs skip it.

### Selection and incremental backfill
- The original digest checks research contributions before applying generic experimental-word exclusions. Explicit theory/numerics, proposed probes, and comparisons with published experiments can retain words such as `measurement`, `platform`, or `spectroscopy`. Reviews and reports of non-target experiments remain excluded; target quantum hardware experiments remain eligible. Selection is heuristic and exposes a reason through `selection_decision`.
- To repair an existing day without regenerating existing summaries, use `python tools/generate_arxiv_daily.py --date YYYY-MM-DD --append-only --candidates-file snapshot.json`, then `python tools/generate_arxiv_portal.py --home-only`.
- The snapshot must contain `date`, all configured `categories`, and a `papers` list in the parser's format, captured from that day's new-submission lists. A date mismatch, missing archive, or category mismatch aborts before API calls. Backfills never fetch the live `/new` list for an older date.
- Only newly selected arXiv IDs are enriched. Existing article objects are retained even if selection rules change. Duplicate candidate IDs are skipped, usage counters are accumulated with an `incremental_runs` audit, and rerunning the same snapshot makes no API calls or file changes. Kim Group is not run or modified.

## Bootstrap behavior
- Requires Python 3.10+
- Creates a local `.venv`
- Installs or upgrades project dependencies from `requirements.txt`
- Attempts to install Python automatically if it is missing or too old

## Publish
1. Upload the full contents of this folder to the repository root of `LaserWong.github.io`.
2. GitHub Pages will serve the repository root.
3. The root page shows the shared portal with `arXiv Daily Archive` and `arXiv Daily Archive_cornell`.
4. If GitHub Actions are enabled, the workflow will regenerate both archives daily and commit new output.

## Schedule
- GitHub checks at minute 23 of New York hours 00-09, plus 11:43, 14:43, and 17:43 New York time. The schedules explicitly set `timezone: America/New_York`, including daylight-saving transitions. The extra daytime checks provide recovery opportunities after delayed or missed schedule events. Scheduled execution still skips New York weekends.
- Additional morning triggers at 05:17, 07:47, and 09:37 provide retry opportunities. Logs record the triggering cron and actual New York start time so delayed or absent runs can be distinguished from source or generator failures. GitHub schedule delivery remains best-effort.
- `tools/sync_arxiv_daily.py` uses `America/New_York` for the target date and scans the last seven calendar days represented in arXiv's recent announcements. Existing complete archives are preserved independently for each track. Missing announcement dates are recovered even when today's pages already exist; dates without an arXiv announcement get no fabricated empty page.
- Date discovery also checks each selected category's `/new` header, so a stale `/recent` index cannot hide an already published new batch. The Actions summary lists generated, preserved, and failed archives and explicitly warns when the requested current date was not found. An explicitly requested manual date that is unavailable fails visibly rather than reporting a successful no-op.
- Candidate IDs already archived on an earlier date in the same track are skipped and recorded in the source audit. This avoids paying for or reposting a paper that moves between dated listings after a revision or metadata change.
- Before any summary API calls, each category's `/new` announcement date and entry count are checked. A different date triggers recovery from the dated `/recent` sections, with complete pagination and batched arXiv API abstracts. Cross-lists stay excluded as in the existing new-submission selection. A later v2 does not discard a paper listed in the original announcement batch. Incomplete or unavailable source data aborts that archive instead of being relabeled as today's content.
- Each new archive records its announcement date, candidate IDs, and source URLs in `source.json`.
- Successfully completed archives are committed even if another missing archive fails. Subsequent runs retry the incomplete track without paying again for completed days. GitHub schedule delivery itself can still be delayed; recovery covers the recent-list window rather than guaranteeing an exact delivery time.
- Queued jobs check out the latest `main` when execution starts, so an older scheduled event sees archives committed by earlier jobs. Output commits rebase onto current `main` before a normal push; conflicts fail visibly without forcing an overwrite.
- Manual Actions runs accept an optional `date` (`YYYY-MM-DD`) within the recent window and the existing `archive` choice. They also preserve completed content. For an intentional full regeneration, use the generator directly; for omitted-paper additions use the append-only mode described above.

## Notes
- `arXiv Daily Archive` keeps the original Chinese interface with DeepSeek summaries.
- `arXiv Daily Archive_cornell` keeps the Cornell-style English filtering and ranking.
- Automatic Python installation may require administrator / sudo permissions depending on the machine.
