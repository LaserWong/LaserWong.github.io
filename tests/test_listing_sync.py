import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import arxiv_listing as listing
import generate_arxiv_daily as original
import sync_arxiv_daily as syncer


def row(pid, cross=False):
    return (f'<dt><a title="Abstract" href="/abs/{pid}">arXiv:{pid}</a>'
            + (' (cross-list from quant-ph)' if cross else '') + '</dt>'
            '<dd><div class="list-title">Title: A theoretical model</div></dd>')


def recent(date, rows, count=None, continued=False):
    total = len(rows) if count is None else count
    prefix = 'continued, showing last' if continued else 'showing first'
    return f'<dl id="articles"><h3>{date} ({prefix} {len(rows)} of {total} entries )</h3>' + ''.join(rows) + '</dl>'


def new(date='Friday, 4 December 2026', count=1):
    return (f'<h3>Showing new listings for {date}</h3><dl id="articles">'
            f'<h3>New submissions (showing {count} of {count} entries)</h3>'
            + row('2612.04440').replace('</dd>', '<p class="mathjax">A theoretical model.</p></dd>') + '</dl>')


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.sleep = patch.object(listing.time, 'sleep')
        self.sleep.start()
        self.addCleanup(self.sleep.stop)

    def test_new_york_date_at_utc_midnight_and_dst(self):
        for value, expected in [('2026-12-04T02:00:00+00:00', '2026-12-03'),
                                ('2026-07-04T03:00:00+00:00', '2026-07-03')]:
            self.assertEqual(listing.new_york_today(dt.datetime.fromisoformat(value)).isoformat(), expected)

    def test_missing_date_header_fails_closed(self):
        with self.assertRaises(ValueError):
            listing.listing_date('<h3>New submissions</h3>')

    def test_current_batch_date_and_count_are_checked(self):
        source = listing.ListingSource(Mock(return_value=new()), log=Mock())
        snapshot = source.snapshot('2026-12-04', ['cond-mat'], original.parse_new_submissions)
        self.assertEqual(snapshot['date'], '2026-12-04')
        self.assertEqual(len(snapshot['papers']), 1)
        broken = listing.ListingSource(Mock(return_value=new(count=2)), log=Mock())
        with self.assertRaisesRegex(ValueError, 'Incomplete new-submission'):
            broken.snapshot('2026-12-04', ['cond-mat'], original.parse_new_submissions)

    def test_stale_new_feed_uses_requested_historical_date(self):
        source = listing.ListingSource(Mock(return_value=new()), log=Mock())
        rows = listing.recent_sections(recent('Thu, 3 Dec 2026', [row('2612.02726')]))['2026-12-03']['rows']
        source.metadata['2612.02726'] = {'version': 2, 'abstract': 'A theoretical model of a quantum system.'}
        with patch.object(source, 'historical_rows', return_value=(rows, ['dated-url'])) as history:
            result = source.snapshot('2026-12-03', ['cond-mat'], original.parse_new_submissions)
        history.assert_called_once_with('cond-mat', '2026-12-03')
        self.assertEqual([p['id'] for p in result['papers']], ['2612.02726'])
        self.assertEqual(result['source_urls'], ['dated-url'])

    def test_unavailable_historical_batch_never_uses_todays_papers(self):
        source = listing.ListingSource(Mock(return_value=new()), log=Mock())
        with patch.object(source, 'historical_rows', side_effect=ValueError('unavailable')):
            with self.assertRaisesRegex(ValueError, 'unavailable'):
                source.snapshot('2026-12-03', ['cond-mat'], original.parse_new_submissions)

    def test_crosslists_excluded_and_continued_page_is_complete(self):
        first = recent('Fri, 4 Dec 2026', [row('2612.04440')], count=2000)
        first += recent('Thu, 3 Dec 2026', [row('2612.02726')], count=2)
        second = recent('Thu, 3 Dec 2026', [row('2612.02727', True)], count=2, continued=True)
        source = listing.ListingSource(Mock(side_effect=[first, second]), log=Mock())
        rows, urls = source.historical_rows('cs', '2026-12-03')
        self.assertEqual([r[0] for r in rows], ['2612.02726'])
        self.assertEqual(len(urls), 2)

    def test_changed_counts_and_truncated_pages_abort(self):
        first = recent('Fri, 4 Dec 2026', [row('2612.04440')], count=2000)
        first += recent('Thu, 3 Dec 2026', [row('2612.02726')], count=2)
        second = recent('Thu, 3 Dec 2026', [row('2612.02727')], count=3, continued=True)
        source = listing.ListingSource(Mock(side_effect=[first, second]), log=Mock())
        with self.assertRaisesRegex(ValueError, 'changed during pagination'):
            source.historical_rows('cs', '2026-12-03')
        with self.assertRaisesRegex(ValueError, 'Truncated'):
            listing.recent_sections(recent('Thu, 3 Dec 2026', [row('2612.02726')]).replace('first 1', 'first 2'))

    def test_partial_api_results_abort(self):
        source = listing.ListingSource(Mock(return_value='<feed xmlns="http://www.w3.org/2005/Atom"/>'), log=Mock())
        with self.assertRaisesRegex(ValueError, 'incomplete historical abstracts'):
            source.load_metadata(['2612.02726'])

    def test_covered_category_gap_is_empty_but_stale_inventory_fails(self):
        html = recent('Fri, 4 Dec 2026', [row('2612.04440')])
        html += recent('Wed, 2 Dec 2026', [row('2612.02398')])
        source = listing.ListingSource(Mock(return_value=html), log=Mock())
        self.assertEqual(source.historical_rows('math-ph', '2026-12-03')[0], [])
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            source.historical_rows('math-ph', '2026-12-05')

    def test_recent_date_inventory_follows_pagination(self):
        source = listing.ListingSource(Mock(return_value='fixture'), log=Mock())
        with patch.object(listing, 'recent_sections', side_effect=[
            {'2026-12-04': {'rows': [None] * 2000}},
            {'2026-12-03': {'rows': [None] * 40}},
        ]):
            self.assertEqual(source.recent_dates(), ['2026-12-03', '2026-12-04'])
        self.assertEqual(source.fetch.call_count, 2)

    def test_snapshot_date_category_and_metadata_validation(self):
        snapshot = {'date': '2026-12-03', 'categories': ['cond-mat'],
                    'papers': [{'category': 'cond-mat', 'abstract': 'test'}]}
        listing.validate_snapshot(snapshot, '2026-12-03', ['cond-mat'])
        for date, cats in [('2026-12-04', ['cond-mat']), ('2026-12-03', ['quant-ph'])]:
            with self.assertRaises(ValueError):
                listing.validate_snapshot(snapshot, date, cats)

    def test_new_feed_discovers_today_when_recent_is_stale(self):
        source = listing.ListingSource(Mock(return_value=new()), log=Mock())
        with patch.object(source, 'recent_dates', return_value=['2026-12-03']):
            self.assertEqual(source.announcement_dates(['cond-mat', 'quant-ph', 'cond-mat']),
                             ['2026-12-03', '2026-12-04'])
        self.assertEqual(source.fetch.call_count, 2)
        source.snapshot('2026-12-04', ['cond-mat'], original.parse_new_submissions)
        self.assertEqual(source.fetch.call_count, 2)

    def test_recent_dates_retained_when_new_is_stale_or_unavailable(self):
        source = listing.ListingSource(Mock(side_effect=[new(), ValueError('unavailable')]), log=Mock())
        with patch.object(source, 'recent_dates', return_value=['2026-12-04', '2026-12-07']):
            self.assertEqual(source.announcement_dates(['cond-mat', 'cs']),
                             ['2026-12-04', '2026-12-07'])
        self.assertTrue(any('failed' in call.args[0] for call in source.log.call_args_list))


class SyncTests(unittest.TestCase):
    def test_only_real_announced_weekdays_within_window(self):
        dates = ['2026-11-20', '2026-11-28', '2026-11-30', '2026-12-02', '2026-12-03', '2026-12-04', '2026-12-07']
        self.assertEqual(syncer.pending_dates(dates, dt.date(2026, 12, 4)),
                         ['2026-11-30', '2026-12-02', '2026-12-03', '2026-12-04'])

    def test_complete_requires_both_files_and_matching_source_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); day = root / '2026-12-04'; day.mkdir()
            (day / 'papers.json').write_text('[{"id":"2612.04440"}]')
            self.assertFalse(syncer.is_complete(root, day.name))
            (day / 'index.html').write_text('page')
            self.assertTrue(syncer.is_complete(root, day.name))
            (day / 'source.json').write_text('{"date":"2026-12-03"}')
            self.assertFalse(syncer.is_complete(root, day.name))

    def test_missing_yesterday_recovered_even_when_today_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for slug in ['original', 'kim']:
                day = root / slug / '2026-12-04'; day.mkdir(parents=True)
                (day / 'index.html').write_text('unchanged')
                (day / 'papers.json').write_text('[]')
            mods = [SimpleNamespace(load_config=lambda slug=slug: {'categories': ['cond-mat'], 'output_root': slug},
                                    parse_new_submissions=Mock(), generate=Mock(), log=Mock())
                    for slug in ['original', 'kim']]
            source = Mock()
            source.announcement_dates.return_value = ['2026-12-03', '2026-12-04']
            source.snapshot.return_value = {'date': '2026-12-03', 'papers': []}
            with patch.object(syncer, 'ROOT', root), patch.object(syncer, 'original', mods[0]), \
                 patch.object(syncer, 'kim', mods[1]), patch.object(syncer.portal, 'write_home_page'):
                report = syncer.sync(dt.date(2026, 12, 4), source=source)
            self.assertTrue(report['target_announced'])
            self.assertEqual([r['status'] for r in report['archives']],
                             ['generated', 'generated', 'preserved', 'preserved'])
            for mod in mods:
                mod.generate.assert_called_once_with(date_str='2026-12-03', source_snapshot={'date': '2026-12-03', 'papers': []})
            self.assertEqual((root / 'kim/2026-12-04/index.html').read_text(), 'unchanged')

    def test_no_announcement_creates_no_archive_or_api_calls(self):
        source = Mock(); source.announcement_dates.return_value = ['2026-11-20']
        with patch.object(syncer.portal, 'write_home_page'), patch.object(syncer.original, 'generate') as generate:
            report = syncer.sync(dt.date(2026, 12, 4), source=source)
        source.snapshot.assert_not_called(); generate.assert_not_called()
        self.assertFalse(report['target_announced'])

    def test_explicit_unavailable_date_fails_after_reporting(self):
        source = Mock(); source.announcement_dates.return_value = ['2026-12-02']
        reporter = Mock()
        with patch.object(syncer.portal, 'write_home_page'), patch.object(syncer.original, 'generate') as generate:
            with self.assertRaisesRegex(RuntimeError, 'Requested announcement date'):
                syncer.sync(dt.date(2026, 12, 4), only_date='2026-12-03', source=source,
                            report_callback=reporter)
        source.snapshot.assert_not_called(); generate.assert_not_called()
        self.assertFalse(reporter.call_args.args[0]['target_announced'])

    def test_job_summary_distinguishes_unpublished_from_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / 'summary.txt'
            report = {'target': '2026-12-08', 'latest_source': '2026-12-07',
                      'target_announced': False,
                      'archives': [{'date': '2026-12-07', 'archive': 'original', 'status': 'preserved'}]}
            with patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary), 'GITHUB_ACTIONS': 'true'}), \
                 patch.object(syncer.original, 'log') as log:
                syncer.write_job_summary(report)
            self.assertIn('has not published that date', summary.read_text())
            self.assertIn('0 generated, 1 preserved, 0 failed', summary.read_text())
            self.assertTrue(any('::warning' in call.args[0] for call in log.call_args_list))
            report['target_announced'] = True
            with patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary), 'GITHUB_ACTIONS': 'true'}), \
                 patch.object(syncer.original, 'log') as log:
                syncer.write_job_summary(report)
            self.assertFalse(any('::warning' in call.args[0] for call in log.call_args_list))

    def test_one_failed_track_does_not_prevent_other_track_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            mods = [SimpleNamespace(load_config=lambda slug=slug: {'categories': ['cond-mat'], 'output_root': slug},
                                    parse_new_submissions=Mock(), generate=Mock(), log=Mock())
                    for slug in ['original', 'kim']]
            mods[0].generate.side_effect = RuntimeError('temporary failure')
            source = Mock(); source.announcement_dates.return_value = ['2026-12-03']
            source.snapshot.return_value = {'date': '2026-12-03', 'papers': []}
            reporter = Mock()
            with patch.object(syncer, 'ROOT', Path(tmp)), patch.object(syncer, 'original', mods[0]), \
                 patch.object(syncer, 'kim', mods[1]), patch.object(syncer.portal, 'write_home_page') as home:
                with self.assertRaisesRegex(RuntimeError, 'Incomplete archives'):
                    syncer.sync(dt.date(2026, 12, 4), source=source, report_callback=reporter)
            mods[1].generate.assert_called_once()
            home.assert_called_once()
            self.assertEqual([r['status'] for r in reporter.call_args.args[0]['archives']],
                             ['failed', 'generated'])

    def test_previous_archive_ids_are_not_regenerated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); old = root / '2026-12-02'; old.mkdir()
            (old / 'papers.json').write_text('[{"id":"2612.02399"}]')
            snapshot = {'date': '2026-12-03', 'papers': [{'id': '2612.02399'}, {'id': '2612.02726'}]}
            result = syncer.without_previous_papers(snapshot, root, '2026-12-03')
            self.assertEqual(result['papers'], [{'id': '2612.02726'}])
            self.assertEqual(result['skipped_previously_archived_ids'], ['2612.02399'])
            self.assertEqual(len(snapshot['papers']), 2)

    def test_staging_excludes_incomplete_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for date in ['2026-12-03', '2026-12-04']:
                day = root / 'arxiv_daily' / date; day.mkdir(parents=True)
                (day / 'papers.json').write_text('[]')
            (root / 'arxiv_daily/2026-12-03/index.html').write_text('complete')
            with patch.object(syncer, 'ROOT', root), patch('subprocess.run') as run:
                syncer.stage_completed()
            args = run.call_args.args[0]
            self.assertEqual(len(args), 4)
            self.assertTrue(args[-1].endswith('2026-12-03'))


if __name__ == '__main__':
    unittest.main()
