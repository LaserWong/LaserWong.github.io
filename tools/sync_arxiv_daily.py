"""Catch up missing announced weekdays without regenerating completed archives."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path

import generate_arxiv_daily as original
import generate_arxiv_daily_cornell as kim
import generate_arxiv_portal as portal
from arxiv_listing import ListingSource, new_york_today

ROOT = Path(__file__).resolve().parent.parent


def is_complete(root, date):
    day = root / date
    if not (day / "index.html").is_file() or not (day / "papers.json").is_file():
        return False
    try:
        papers = json.loads((day / "papers.json").read_text(encoding="utf-8-sig"))
        if not isinstance(papers, list) or any(not p.get("id") for p in papers):
            return False
        source = day / "source.json"
        return not source.exists() or json.loads(source.read_text(encoding="utf-8"))["date"] == date
    except (ValueError, KeyError, OSError, AttributeError):
        return False


def pending_dates(available, through, lookback_days=7, only_date=None):
    start = through - dt.timedelta(days=lookback_days - 1)
    return sorted(date for date in available
                  if start <= dt.date.fromisoformat(date) <= through
                  and dt.date.fromisoformat(date).weekday() < 5
                  and (only_date is None or date == only_date))


def without_previous_papers(snapshot, root, date):
    seen = set()
    for path in root.glob("*/papers.json"):
        if path.parent.name < date:
            papers = json.loads(path.read_text(encoding="utf-8-sig"))
            seen.update(paper["id"] for paper in papers)
    skipped = sorted({paper["id"] for paper in snapshot["papers"]} & seen)
    if not skipped:
        return snapshot
    original.log(f"[sync] {date} {root.name}: preserving {len(skipped)} papers already in earlier archives")
    return {**snapshot, "skipped_previously_archived_ids": skipped,
            "papers": [paper for paper in snapshot["papers"] if paper["id"] not in seen]}


def sync(through=None, archive="both", only_date=None, lookback_days=7, source=None,
         report_callback=None):
    through = through or new_york_today()
    if lookback_days < 1 or lookback_days > 7:
        raise ValueError("Recent-list recovery supports a 1-7 calendar-day window")
    if only_date:
        requested = dt.date.fromisoformat(only_date)
        if not through - dt.timedelta(days=lookback_days - 1) <= requested <= through:
            raise ValueError("Requested date is outside the recent announcement recovery window")
    source = source or ListingSource(original.fetch_text, original.log)
    modules = [original, kim] if archive == "both" else [original]
    configs = [module.load_config() for module in modules]
    categories = list(dict.fromkeys(cat for config in configs for cat in config["categories"]))
    available = source.announcement_dates(categories)
    dates = pending_dates(available, through, lookback_days, only_date)
    target = only_date or through.isoformat()
    report = {"target": target, "latest_source": max(available, default="none"),
              "target_announced": target in available, "archives": []}
    original.log(f"[sync] Requested through {through}; target {target}; "
                 f"latest source announcement {report['latest_source']}")
    errors = []
    for date in dates:
        for module, config in zip(modules, configs):
            root = ROOT / config["output_root"]
            item = {"date": date, "archive": root.name, "status": "preserved"}
            report["archives"].append(item)
            if is_complete(root, date):
                original.log(f"[sync] {date} {root.name}: already complete; preserving existing content")
                continue
            try:
                snapshot = source.snapshot(date, config["categories"], module.parse_new_submissions)
                snapshot = without_previous_papers(snapshot, root, date)
                module.generate(date_str=date, source_snapshot=snapshot)
                item["status"] = "generated"
            except Exception as exc:
                item["status"] = "failed"
                original.log(f"[sync] {date} {root.name}: failed ({type(exc).__name__}): {exc}")
                errors.append((date, root.name))
    portal.write_home_page()
    if not dates:
        original.log("[sync] No matching arXiv announcement dates; no empty archives created")
    if not report["target_announced"]:
        original.log(f"[sync] Target {target} is not present in the checked arXiv listings; "
                     "this run has not published that date")
    if report_callback:
        report_callback(report)
    if errors:
        raise RuntimeError(f"Incomplete archives will be retried on the next run: {errors}")
    if only_date and not report["target_announced"]:
        raise RuntimeError(f"Requested announcement date {target} is not available from arXiv")
    return report


def write_job_summary(report):
    rows = report["archives"]
    lines = ["## arXiv archive synchronization", "",
             f"Requested date (New York): **{report['target']}**",
             f"Latest checked arXiv announcement: **{report['latest_source']}**", ""]
    if not report["target_announced"]:
        message = (f"No announcement for {report['target']} was found in the checked arXiv listings. "
                   "This run has not published that date. No empty archive was created.")
        lines.extend([message, ""])
        if os.environ.get("GITHUB_ACTIONS") == "true":
            original.log("::warning title=Requested archive not published::" + message)
    lines.extend(["| Date | Archive | Result |", "| --- | --- | --- |"])
    lines.extend(f"| {row['date']} | {row['archive']} | {row['status']} |" for row in rows)
    counts = {status: sum(row["status"] == status for row in rows)
              for status in ("generated", "preserved", "failed")}
    totals = ", ".join(f"{count} {status}" for status, count in counts.items())
    original.log("[sync] Result: " + totals)
    lines.extend(["", totals, ""])
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as stream:
            stream.write("\n".join(lines))


def stage_completed():
    """Stage only complete dated outputs after a partially successful workflow."""
    import subprocess
    paths = []
    for slug in ("arxiv_daily", "arxiv_daily_cornell"):
        root = ROOT / slug
        if not root.exists():
            continue
        for day in root.iterdir():
            if day.is_dir() and is_complete(root, day.name):
                paths.append(str(day.relative_to(ROOT)))
        for filename in ("index.html", "latest.html"):
            if (root / filename).exists():
                paths.append(str((root / filename).relative_to(ROOT)))
    paths.extend(path for path in ("index.html", ".nojekyll") if (ROOT / path).exists())
    for start in range(0, len(paths), 200):
        subprocess.run(["git", "add", "--", *paths[start:start + 200]], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", help="Recover only this announced date; completed content is preserved")
    parser.add_argument("--through", help="Latest allowed date, defaults to today's date in New York")
    parser.add_argument("--archive", choices=("both", "original"), default="both")
    parser.add_argument("--lookback-days", type=int, default=7)
    parser.add_argument("--stage-completed", action="store_true")
    args = parser.parse_args()
    if args.stage_completed:
        stage_completed()
    else:
        sync(dt.date.fromisoformat(args.through) if args.through else None,
             args.archive, args.date or None, args.lookback_days,
             report_callback=write_job_summary)


if __name__ == "__main__":
    main()
