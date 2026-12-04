"""Catch up missing announced weekdays without regenerating completed archives."""
from __future__ import annotations

import argparse
import datetime as dt
import json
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


def sync(through=None, archive="both", only_date=None, lookback_days=7, source=None):
    through = through or new_york_today()
    if lookback_days < 1 or lookback_days > 7:
        raise ValueError("Recent-list recovery supports a 1-7 calendar-day window")
    if only_date:
        requested = dt.date.fromisoformat(only_date)
        if not through - dt.timedelta(days=lookback_days - 1) <= requested <= through:
            raise ValueError("Requested date is outside the recent announcement recovery window")
    source = source or ListingSource(original.fetch_text, original.log)
    dates = pending_dates(source.recent_dates(), through, lookback_days, only_date)
    modules = [original, kim] if archive == "both" else [original]
    errors = []
    for date in dates:
        for module in modules:
            config = module.load_config()
            root = ROOT / config["output_root"]
            if is_complete(root, date):
                original.log(f"[sync] {date} {root.name}: already complete; preserving existing content")
                continue
            try:
                snapshot = source.snapshot(date, config["categories"], module.parse_new_submissions)
                snapshot = without_previous_papers(snapshot, root, date)
                module.generate(date_str=date, source_snapshot=snapshot)
            except Exception as exc:
                original.log(f"[sync] {date} {root.name}: failed ({type(exc).__name__}): {exc}")
                errors.append((date, root.name))
    portal.write_home_page()
    if not dates:
        original.log("[sync] No matching arXiv announcement dates; no empty archives created")
    if errors:
        raise RuntimeError(f"Incomplete archives will be retried on the next run: {errors}")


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
             args.archive, args.date or None, args.lookback_days)


if __name__ == "__main__":
    main()
