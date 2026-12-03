import copy
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import generate_arxiv_daily as daily


def paper(title, abstract, category="cond-mat", paper_id="2612.02398"):
    return {"id": paper_id, "title": title, "abstract": abstract,
            "category": category, "url": f"https://arxiv.org/abs/{paper_id}"}


class SelectionTests(unittest.TestCase):
    def test_theory_is_not_vetoed_by_experimental_vocabulary(self):
        cases = [
            ("Integrable Halperin fractional quantum Hall edges beyond free theory",
             "We solve an integrable edge theory by Bethe ansatz and exact diagonalization. "
             "The results can be probed by capacitive microwave spectroscopy."),
            ("Hydrodynamics of measurement records",
             "We obtain a stochastic process and exact mappings for monitored random circuits."),
            ("Quantum trajectories", "We simulate a spin chain. Measurements show universal scaling."),
            ("A numerical platform", "We compare numerical simulations with published experimental measurements."),
            ("A molecular dynamics model", "Existing Raman spectroscopy measurements show agreement with our simulations."),
            ("Force sensors", "We show that quantum squeezed states shift the measurement sensitivity of a device."),
            ("Transport scaling", "Reanalysis of publicly available measurements yields a scaling law for devices."),
            ("Optical dynamics", "We develop a transferable model to extract carrier dynamics from an experimental probe."),
            ("Photonic implementation", "We show that the Hardy constraints impose a monogamy relation. "
             "We propose a feasible implementation with compatible measurements."),
        ]
        for title, abstract in cases:
            with self.subTest(title=title):
                p = paper(title, abstract)
                self.assertTrue(daily.should_include(p))
                self.assertFalse(daily.is_target_experimental_paper(p))

    def test_nontarget_experiments_remain_excluded_with_supporting_theory(self):
        cases = [
            ("Experimental validation of a field emission material", "Numerical simulations explain our measurements."),
            ("Metal film", "We measured the transport of a metal film and computed a theoretical band structure."),
            ("Crystal transport", "We measured a previously studied crystal and compared with numerical calculations."),
            ("Structural dynamics", "Using scanning tunneling microscopy, we observed rotation and compared with molecular dynamics."),
            ("Transport in a hole gas", "A Hamiltonian reproduces the simultaneously measured linear transport."),
            ("Steel impact testing", "We used a combined experimental and computational approach with simulations."),
        ]
        for title, abstract in cases:
            with self.subTest(title=title):
                self.assertEqual(daily.selection_decision(paper(title, abstract)),
                                 (False, "nontarget_experimental_report"))

    def test_target_hardware_and_hyphenated_topics(self):
        cases = [
            ("Real-time quantum decoding", "We perform an end-to-end demonstration on trapped-ion qubits."),
            ("A many-body twist measurement", "We measure the invariant on IBM superconducting processors."),
            ("Benchmarking quantum diagonalization", "Using IBM superconducting quantum devices, we benchmark numerical results."),
            ("Qubit calibration", "For superconducting qubits we report three case studies on a five-qubit chip."),
            ("Experimental demonstration", "A Bose-Einstein condensate realizes a quantum simulation."),
        ]
        for title, abstract in cases:
            with self.subTest(title=title):
                p = paper(title, abstract, "quant-ph")
                self.assertTrue(daily.should_include(p))
                self.assertTrue(daily.is_target_experimental_paper(p))

    def test_review_self_identification_can_appear_late(self):
        p = paper("Raman spectroscopy", "Background physics and materials. " * 12 +
                  "This review integrates experimental and first-principles results.")
        self.assertEqual(daily.selection_decision(p), (False, "review_or_nonresearch"))

    def test_incidental_review_word_is_not_a_review_article(self):
        p = paper("Automated superconducting qubit calibration",
                  "States are saved for review. We report three case studies on a five-qubit chip.")
        self.assertTrue(daily.should_include(p))

    def test_selection_deduplicates_and_preserves_existing_ids(self):
        old = paper("Old", "Not selected under current rules", paper_id="2612.00001")
        new = paper("Edge theory", "Exact diagonalization and spectroscopy.")
        crosslist = {**new, "category": "math-ph"}
        self.assertEqual(daily.select_missing_papers([old, new, crosslist], [old],
                                                   ["cond-mat", "math-ph"]), [new])


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.day = self.root / "arxiv_daily" / "2026-12-02"
        self.day.mkdir(parents=True)
        self.old = {**paper("Existing paper", "Original abstract", paper_id="2612.00001"),
                    "summary": "original summary unchanged", "summary_source": "openai", "custom": [1, 2]}
        self.new = paper("Integrable edges", "Bethe ansatz and spectroscopy.")
        self.config = {"categories": ["cond-mat"], "enable_fulltext_summary": False}
        self.snapshot = self.root / "candidates.json"
        self.write_snapshot()
        (self.day / "papers.json").write_text(json.dumps([self.old]), encoding="utf-8")
        (self.day / "usage.json").write_text(json.dumps({"openai_model": "old-model", "usage": {
            "openai_requests": 190, "openai_total_tokens": 1000}}), encoding="utf-8")
        self.stack.enter_context(patch.object(daily, "ROOT", self.root))
        self.stack.enter_context(patch.object(daily, "load_config", return_value=self.config))
        self.stack.enter_context(patch.object(daily, "log"))
        self.key = self.stack.enter_context(patch.object(daily, "load_openai_api_key", return_value="test-key"))
        self.fetch = self.stack.enter_context(patch.object(daily, "fetch_text", side_effect=AssertionError("No live feed")))
        self.render = self.stack.enter_context(patch.object(daily, "build_daily_html", return_value="rendered"))
        usage = {k: 0 for k in ("openai_requests", "openai_prompt_tokens", "openai_completion_tokens",
                                "openai_total_tokens", "openai_successes", "openai_fallbacks", "calls",
                                "fulltext_papers", "abstract_only_papers")}
        usage.update(openai_requests=1, openai_total_tokens=50, openai_successes=1)
        self.enrich = self.stack.enter_context(patch.object(daily, "enrich_papers_parallel", return_value=(
            [{**self.new, "summary": "new summary", "summary_source": "openai"}], usage)))

    def write_snapshot(self, date="2026-12-02", categories=None):
        self.snapshot.write_text(json.dumps({"date": date, "categories": categories or ["cond-mat"],
                                             "papers": [self.old, self.new, self.new]}), encoding="utf-8")

    def run_backfill(self):
        return daily.generate("2026-12-02", append_only=True, candidates_file=self.snapshot)

    def test_appends_only_new_papers_and_accumulates_usage(self):
        self.run_backfill()
        self.assertEqual(self.enrich.call_args.kwargs["papers"], [self.new])
        result = json.loads((self.day / "papers.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(result[0], self.old)
        self.assertEqual([p["id"] for p in result], [self.old["id"], self.new["id"]])
        usage = json.loads((self.day / "usage.json").read_text())
        self.assertEqual(usage["usage"]["openai_requests"], 191)
        self.assertEqual(usage["usage"]["openai_total_tokens"], 1050)
        self.assertEqual(usage["openai_model"], "old-model")
        self.assertEqual(usage["incremental_runs"][0]["added_ids"], [self.new["id"]])
        self.fetch.assert_not_called()

    def test_rerun_is_byte_identical_without_api_calls(self):
        self.run_backfill()
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.enrich.reset_mock()
        self.key.reset_mock()
        self.run_backfill()
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.enrich.assert_not_called()
        self.key.assert_not_called()

    def test_wrong_date_or_categories_fail_before_api_calls(self):
        for date, categories in [("2026-12-03", ["cond-mat"]), ("2026-12-02", ["quant-ph"])]:
            with self.subTest(date=date, categories=categories):
                self.write_snapshot(date, categories)
                with self.assertRaises(ValueError):
                    self.run_backfill()
        self.enrich.assert_not_called()

    def test_requires_existing_archive_and_explicit_snapshot(self):
        with self.assertRaises(ValueError):
            daily.generate(append_only=True)
        with self.assertRaises(ValueError):
            daily.generate("2026-12-02", candidates_file=self.snapshot)
        (self.day / "papers.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_backfill()
        self.enrich.assert_not_called()

    def test_invalid_enrichment_does_not_overwrite_existing_archive(self):
        before = (self.day / "papers.json").read_bytes()
        self.enrich.return_value = ([], copy.deepcopy(self.enrich.return_value[1]))
        with self.assertRaises(ValueError):
            self.run_backfill()
        self.assertEqual((self.day / "papers.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
