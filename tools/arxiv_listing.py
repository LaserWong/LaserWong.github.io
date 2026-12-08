"""Date-checked arXiv batches; historical recovery uses dated recent listings."""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup


def new_york_today(now=None):
    return (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo("America/New_York")).date()


def listing_date(html):
    soup = BeautifulSoup(html, "html.parser")
    for h in soup.select("h3"):
        match = re.search(r"Showing new listings for \w+, (\d+ \w+ \d{4})", h.get_text(" ", strip=True))
        if match:
            return dt.datetime.strptime(match[1], "%d %B %Y").date().isoformat()
    raise ValueError("arXiv new listing has no announcement date")


def validate_snapshot(snapshot, date, categories):
    if snapshot.get("date") != date or snapshot.get("categories") != list(categories):
        raise ValueError("Announcement date/categories do not match the requested archive")
    if any(p["category"] not in categories or not p.get("abstract") for p in snapshot["papers"]):
        raise ValueError("Invalid or incomplete candidate metadata")


def write_source(day_dir, snapshot):
    record = {k: v for k, v in snapshot.items() if k != "papers"}
    record["candidate_ids"] = {cat: [p["id"] for p in snapshot["papers"] if p["category"] == cat]
                               for cat in snapshot["categories"]}
    (day_dir / "source.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


def recent_sections(html):
    soup = BeautifulSoup(html, "html.parser")
    sections = {}
    for dl in soup.select("dl#articles"):
        h = dl.find("h3")
        if h is None:
            continue
        match = re.search(r"\w+, (\d+ \w+ \d{4}) \((?:continued, )?showing (?:first |last )?(\d+) of (\d+) entries", h.get_text(" ", strip=True))
        if not match:
            raise ValueError("Unrecognized dated arXiv listing header")
        date = dt.datetime.strptime(match[1], "%d %b %Y").date().isoformat()
        rows = []
        for tag in dl.find_all("dt", recursive=False):
            link = tag.find("a", title="Abstract")
            dd = tag.find_next_sibling("dd")
            if link is None or dd is None:
                raise ValueError("Incomplete arXiv listing entry")
            paper_id = link.get_text(strip=True).replace("arXiv:", "")
            crosslisted = "cross-list" in tag.get_text().lower()
            rows.append((paper_id, crosslisted, str(tag), str(dd)))
        if len(rows) != int(match[2]):
            raise ValueError("Truncated arXiv listing page")
        sections[date] = {"total": int(match[3]), "rows": rows}
    if not sections:
        raise ValueError("No dated arXiv listing sections")
    return sections


class ListingSource:
    def __init__(self, fetch, log=print):
        self.fetch = fetch
        self.log = log
        self.cache = {}
        self.metadata = {}
        self.last_request = 0.0

    def get(self, url):
        if url not in self.cache:
            time.sleep(max(0.0, 3.0 - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            self.cache[url] = self.fetch(url)
        return self.cache[url]

    def recent_dates(self, category="cond-mat"):
        dates = set()
        for offset in range(0, 20000, 2000):
            sections = recent_sections(self.get(f"https://arxiv.org/list/{category}/recent?skip={offset}&show=2000"))
            dates.update(sections)
            if sum(len(section["rows"]) for section in sections.values()) < 2000:
                return sorted(dates)
        raise ValueError("Recent announcement inventory exceeded pagination limit")

    def announcement_dates(self, categories):
        dates = set(self.recent_dates())
        self.log(f"[source] Latest /recent announcement: {max(dates, default='none')}")
        for category in dict.fromkeys(categories):
            try:
                date = listing_date(self.get(f"https://arxiv.org/list/{category}/new"))
            except Exception as exc:
                self.log(f"[source] {category} /new date check failed ({type(exc).__name__}); "
                         "any pending batch still requires full source validation")
                continue
            self.log(f"[source] {category} /new announcement: {date}")
            # /new and /recent can refresh at different times. Either dated
            # source can discover a batch; snapshot() still validates each one.
            dates.add(date)
        return sorted(dates)

    def historical_rows(self, category, date):
        rows = {}
        urls = []
        expected = None
        for offset in range(0, 20000, 2000):
            url = f"https://arxiv.org/list/{category}/recent?skip={offset}&show=2000"
            sections = recent_sections(self.get(url))
            urls.append(url)
            if date in sections:
                section = sections[date]
                if expected is not None and expected != section["total"]:
                    raise ValueError("arXiv listing changed during pagination; retry later")
                expected = section["total"]
                for row in section["rows"]:
                    rows[row[0]] = row
                if len(rows) == expected:
                    return [row for row in rows.values() if not row[1]], urls
            elif expected is None and min(sections) < date < max(sections):
                # An explicitly covered gap has no announcements in this category.
                return [], urls
            if min(sections) < date or sum(s["total"] for s in sections.values()) < 2000:
                break
        raise ValueError(f"Complete {category} announcement batch unavailable for {date}")

    def load_metadata(self, ids):
        missing = [pid for pid in ids if pid not in self.metadata]
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for start in range(0, len(missing), 100):
            batch = missing[start:start + 100]
            query = urllib.parse.urlencode({"id_list": ",".join(batch), "max_results": len(batch)})
            feed = ET.fromstring(self.get("https://export.arxiv.org/api/query?" + query))
            found = {}
            for entry in feed.findall("a:entry", ns):
                raw_id = entry.findtext("a:id", "", ns).split("/abs/", 1)[-1]
                match = re.fullmatch(r"(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v(\d+))?", raw_id)
                abstract = entry.findtext("a:summary", "", ns).strip()
                if match and abstract:
                    found[match[1]] = {"abstract": abstract, "version": int(match[2] or 1)}
            if set(found) != set(batch):
                raise ValueError("arXiv API returned incomplete historical abstracts")
            self.metadata.update(found)

    def snapshot(self, date, categories, parser):
        papers = []
        urls = []
        for cat in categories:
            url = f"https://arxiv.org/list/{cat}/new"
            html = self.get(url)
            actual_date = listing_date(html)
            if actual_date == date:
                batch = parser(cat, html)
                count = re.search(r"New submissions \(showing (\d+) of (\d+) entries\)", BeautifulSoup(html, "html.parser").get_text(" ", strip=True))
                if not count or len(batch) != int(count[2]) or count[1] != count[2]:
                    raise ValueError(f"Incomplete new-submission batch for {cat}")
                urls.append(url)
            else:
                self.log(f"[source] {cat}: /new is {actual_date}; recovering dated batch {date}")
                rows, recent_urls = self.historical_rows(cat, date)
                urls.extend(recent_urls)
                self.load_metadata([row[0] for row in rows])
                fragments = []
                for pid, _, tag_html, dd_html in rows:
                    meta = self.metadata[pid]
                    # A newly announced paper may already have a v2 by recovery
                    # time. Membership comes from the dated listing, not version.
                    dd = BeautifulSoup(dd_html, "html.parser")
                    abstract = dd.new_tag("p", attrs={"class": "mathjax"})
                    abstract.string = meta["abstract"]
                    dd.find("dd").append(abstract)
                    fragments.append(tag_html + str(dd))
                batch = parser(cat, '<dl id="articles"><h3>New submissions</h3>' + "".join(fragments) + "</dl>")
                if len(batch) != len(fragments):
                    raise ValueError("Historical parser dropped candidates")
            self.log(f"[source] {date} {cat}: {len(batch)} new papers")
            papers.extend(batch)
        snapshot = {"date": date, "categories": list(categories), "source_urls": urls,
                    "fetched_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "papers": papers}
        validate_snapshot(snapshot, date, categories)
        return snapshot
