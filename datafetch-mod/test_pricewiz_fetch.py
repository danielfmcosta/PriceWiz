"""
Tests for pricewiz_fetch (v2, merged).

Run:  python -m unittest test_pricewiz_fetch.py -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pricewiz_fetch as pw


# --------------------------------------------------------------------------
# ERSE schedules
# --------------------------------------------------------------------------

class TestERSESchedules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = pw.build_erse_dataset()

    @staticmethod
    def runs(v):
        out, i = [], 0
        while i < len(v):
            j = i
            while j < len(v) and v[j] == v[i]:
                j += 1
            out.append((i, j, v[i]))
            i = j
        return out

    def test_top_level_keys(self):
        self.assertEqual(
            set(self.data.keys()),
            {"CICLO-DIARIO BI", "CICLO-DIARIO TRI",
             "CICLO-SEMANAL BI", "CICLO-SEMANAL TRI"},
        )

    def test_validate_accepts_generated_dataset(self):
        # Should not raise
        pw.validate_erse_dataset(self.data)

    def test_validate_rejects_wrong_length(self):
        bad = pw.build_erse_dataset()
        bad["CICLO-DIARIO BI"]["WINTER"]["WEEKDAY"] = [pw.V] * 95
        with self.assertRaises(AssertionError):
            pw.validate_erse_dataset(bad)

    def test_validate_rejects_bad_label_for_cycle(self):
        bad = pw.build_erse_dataset()
        bad["CICLO-DIARIO BI"]["WINTER"]["WEEKDAY"][0] = pw.P   # P illegal in BI
        with self.assertRaises(AssertionError):
            pw.validate_erse_dataset(bad)

    def test_diario_bi(self):
        expected = [(0, 32, pw.V), (32, 88, pw.NV), (88, 96, pw.V)]
        for season in ("WINTER", "SUMMER"):
            for day in ("WEEKDAY", "SATURDAY", "SUNDAY"):
                with self.subTest(season=season, day=day):
                    self.assertEqual(
                        self.runs(self.data["CICLO-DIARIO BI"][season][day]),
                        expected)

    def test_diario_tri_winter(self):
        expected = [
            (0,              pw._slot(8),     pw.V),
            (pw._slot(8),    pw._slot(9),     pw.C),
            (pw._slot(9),    pw._slot(10,30), pw.P),
            (pw._slot(10,30),pw._slot(18),    pw.C),
            (pw._slot(18),   pw._slot(20,30), pw.P),
            (pw._slot(20,30),pw._slot(22),    pw.C),
            (pw._slot(22),   96,              pw.V),
        ]
        for day in ("WEEKDAY", "SATURDAY", "SUNDAY"):
            with self.subTest(day=day):
                self.assertEqual(
                    self.runs(self.data["CICLO-DIARIO TRI"]["WINTER"][day]),
                    expected)

    def test_diario_tri_summer(self):
        expected = [
            (0,              pw._slot(8),     pw.V),
            (pw._slot(8),    pw._slot(10,30), pw.C),
            (pw._slot(10,30),pw._slot(13),    pw.P),
            (pw._slot(13),   pw._slot(19,30), pw.C),
            (pw._slot(19,30),pw._slot(21),    pw.P),
            (pw._slot(21),   pw._slot(22),    pw.C),
            (pw._slot(22),   96,              pw.V),
        ]
        for day in ("WEEKDAY", "SATURDAY", "SUNDAY"):
            with self.subTest(day=day):
                self.assertEqual(
                    self.runs(self.data["CICLO-DIARIO TRI"]["SUMMER"][day]),
                    expected)

    def test_semanal_bi_weekday(self):
        expected = [(0, pw._slot(7), pw.V), (pw._slot(7), 96, pw.NV)]
        for season in ("WINTER", "SUMMER"):
            with self.subTest(season=season):
                self.assertEqual(
                    self.runs(self.data["CICLO-SEMANAL BI"][season]["WEEKDAY"]),
                    expected)

    def test_semanal_bi_saturday_winter(self):
        expected = [
            (0,               pw._slot(9,30),  pw.V),
            (pw._slot(9,30),  pw._slot(13),    pw.NV),
            (pw._slot(13),    pw._slot(18,30), pw.V),
            (pw._slot(18,30), pw._slot(22),    pw.NV),
            (pw._slot(22),    96,              pw.V),
        ]
        self.assertEqual(
            self.runs(self.data["CICLO-SEMANAL BI"]["WINTER"]["SATURDAY"]),
            expected)

    def test_semanal_bi_saturday_summer(self):
        expected = [
            (0,            pw._slot(9),  pw.V),
            (pw._slot(9),  pw._slot(14), pw.NV),
            (pw._slot(14), pw._slot(20), pw.V),
            (pw._slot(20), pw._slot(22), pw.NV),
            (pw._slot(22), 96,           pw.V),
        ]
        self.assertEqual(
            self.runs(self.data["CICLO-SEMANAL BI"]["SUMMER"]["SATURDAY"]),
            expected)

    def test_semanal_tri_weekday_winter(self):
        expected = [
            (0,               pw._slot(7),     pw.V),
            (pw._slot(7),     pw._slot(9,30),  pw.C),
            (pw._slot(9,30),  pw._slot(12),    pw.P),
            (pw._slot(12),    pw._slot(18,30), pw.C),
            (pw._slot(18,30), pw._slot(21),    pw.P),
            (pw._slot(21),    96,              pw.C),
        ]
        self.assertEqual(
            self.runs(self.data["CICLO-SEMANAL TRI"]["WINTER"]["WEEKDAY"]),
            expected)

    def test_semanal_tri_weekday_summer(self):
        expected = [
            (0,              pw._slot(7),     pw.V),
            (pw._slot(7),    pw._slot(9,15),  pw.C),
            (pw._slot(9,15), pw._slot(12,15), pw.P),
            (pw._slot(12,15),96,              pw.C),
        ]
        self.assertEqual(
            self.runs(self.data["CICLO-SEMANAL TRI"]["SUMMER"]["WEEKDAY"]),
            expected)

    def test_semanal_tri_saturday_has_no_ponta(self):
        for season in ("WINTER", "SUMMER"):
            with self.subTest(season=season):
                self.assertNotIn(
                    pw.P, self.data["CICLO-SEMANAL TRI"][season]["SATURDAY"])

    def test_all_sundays_are_all_V(self):
        for cycle in ("CICLO-SEMANAL BI", "CICLO-SEMANAL TRI"):
            for season in ("WINTER", "SUMMER"):
                with self.subTest(cycle=cycle, season=season):
                    self.assertEqual(
                        self.data[cycle][season]["SUNDAY"], [pw.V] * 96)


# --------------------------------------------------------------------------
# OMIE expansion
# --------------------------------------------------------------------------

class TestOMIEExpansion(unittest.TestCase):
    def test_normal_24h(self):
        out = pw._hourly_to_96_slots(list(range(24)))
        self.assertEqual(len(out), 96)
        for h in range(24):
            self.assertEqual(out[h*4:h*4+4], [float(h)] * 4)

    def test_spring_forward_23h_padded(self):
        out = pw._hourly_to_96_slots(list(range(23)))
        self.assertEqual(len(out), 96)
        self.assertEqual(out[-1], 22.0)

    def test_fall_back_25h_truncated(self):
        out = pw._hourly_to_96_slots(list(range(25)))
        self.assertEqual(len(out), 96)

    def test_none_and_nan_are_skipped(self):
        # 5 valid inputs surrounded by None/NaN
        mixed = [1.0, None, 3.0, float("nan"), 5.0] + [10.0] * 19
        out = pw._hourly_to_96_slots(mixed)
        self.assertEqual(len(out), 96)
        self.assertEqual(out[0:4], [1.0] * 4)     # first valid value

    def test_empty_returns_none(self):
        self.assertIsNone(pw._hourly_to_96_slots([]))
        self.assertIsNone(pw._hourly_to_96_slots([None, float("nan")]))


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

class TestConfig(unittest.TestCase):
    def test_defaults_when_no_file(self):
        cfg = pw.load_config(Path("/nonexistent/nowhere.json"))
        self.assertEqual(cfg["omie"]["output_file"], "omie.data")
        self.assertEqual(cfg["omie"]["minmax_file"], "minmax_omie.data")
        self.assertEqual(cfg["omie"]["minmax_window_days"], 7)
        self.assertEqual(cfg["suppliers"]["output_file"], "suppliers.data")

    def test_user_config_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            cfg_path = Path(d) / "cfg.json"
            cfg_path.write_text(json.dumps({
                "output_folder": "/tmp/somewhere",
                "omie": {"minmax_window_days": 14},
            }))
            cfg = pw.load_config(cfg_path)
            self.assertEqual(cfg["output_folder"], "/tmp/somewhere")
            self.assertEqual(cfg["omie"]["minmax_window_days"], 14)
            # Unspecified keys fall back to defaults
            self.assertEqual(cfg["omie"]["output_file"], "omie.data")
            self.assertEqual(cfg["omie"]["minmax_file"], "minmax_omie.data")
            self.assertEqual(cfg["erse"]["output_file"], "erse.data")

    def test_malformed_file_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            cfg_path = Path(d) / "bad.json"
            cfg_path.write_text("{ not valid json")
            cfg = pw.load_config(cfg_path)
            self.assertEqual(cfg, pw._merged(pw.DEFAULT_CONFIG, {}))

    def test_merged_does_not_mutate_defaults(self):
        pw._merged(pw.DEFAULT_CONFIG, {"omie": {"minmax_window_days": 30}})
        # Original DEFAULT_CONFIG must still show 7
        self.assertEqual(pw.DEFAULT_CONFIG["omie"]["minmax_window_days"], 7)


# --------------------------------------------------------------------------
# I/O
# --------------------------------------------------------------------------

class TestAtomicWrite(unittest.TestCase):
    def test_atomic_write_creates_final_file_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "out.data"
            pw._atomic_write_json(p, [1, 2, 3])
            self.assertTrue(p.exists())
            self.assertFalse(p.with_suffix(".data.tmp").exists())
            self.assertEqual(json.loads(p.read_text()), [1, 2, 3])

    def test_write_erse_produces_valid_file(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            self.assertTrue(pw.write_erse(cfg))
            data = json.loads((Path(d) / "erse.data").read_text())
            pw.validate_erse_dataset(data)      # round-trip validation


# --------------------------------------------------------------------------
# OMIE output files (mocked fetch)
# --------------------------------------------------------------------------

import datetime as dt
from unittest.mock import patch


def _fake_df(dates_and_prices):
    """Build a pandas-like DataFrame the real code can consume.

    dates_and_prices: list of (date, [24 hourly prices]). Missing days are
    simply omitted, mirroring OMIE's behaviour when a day isn't published.
    """
    import pandas as pd
    rows = []
    for d, hourly in dates_and_prices:
        row = {"DATE": pd.Timestamp(d), "CONCEPT": "PRICE_PT"}
        for i, p in enumerate(hourly, start=1):
            row[f"H{i}"] = p
        rows.append(row)
    return pd.DataFrame(rows)


class TestWriteOmie(unittest.TestCase):
    """write_omie() tested with a mocked _fetch_omie_window."""

    def test_all_files_written_with_full_data(self):
        today    = dt.date.today()
        tomorrow = today + dt.timedelta(days=1)
        # 7 days of history + today + tomorrow, all available
        days = [(today - dt.timedelta(days=i), [10.0 + i] * 24) for i in range(1, 8)]
        days += [(today, [50.0] * 24), (tomorrow, [60.0] * 24)]
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            combined = json.loads((Path(d) / "omie.data").read_text())
            self.assertEqual(len(combined), 192)
            # First half is today
            self.assertTrue(all(v == 50.0 for v in combined[:96]))
            # Second half is tomorrow
            self.assertTrue(all(v == 60.0 for v in combined[96:]))

            minmax = json.loads((Path(d) / "minmax_omie.data").read_text())
            self.assertEqual(set(minmax.keys()), {"min", "max"})
            # Past 7 days had prices 11..17, so min=11, max=17
            self.assertEqual(minmax["min"], 11.0)
            self.assertEqual(minmax["max"], 17.0)

    def test_tomorrow_half_zero_fills_when_missing(self):
        today = dt.date.today()
        # Today present, tomorrow absent
        days = [(today - dt.timedelta(days=i), [20.0] * 24) for i in range(1, 8)]
        days += [(today, [30.0] * 24)]
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            combined = json.loads((Path(d) / "omie.data").read_text())
            self.assertEqual(len(combined), 192)
            # Today half has data
            self.assertTrue(all(v == 30.0 for v in combined[:96]))
            # Tomorrow half is all zeros
            self.assertEqual(combined[96:], [0.0] * 96)

    def test_today_missing_is_fatal(self):
        today = dt.date.today()
        # Past days only, no today
        days = [(today - dt.timedelta(days=i), [20.0] * 24) for i in range(1, 8)]
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertFalse(pw.write_omie(cfg))
            # No files were written
            self.assertFalse((Path(d) / "omie.data").exists())
            self.assertFalse((Path(d) / "minmax_omie.data").exists())

    def test_minmax_uses_only_past_days(self):
        """Today's and tomorrow's prices must not contaminate the minmax."""
        today    = dt.date.today()
        tomorrow = today + dt.timedelta(days=1)
        # Past prices in [11, 17]; today and tomorrow are way outside that range
        days = [(today - dt.timedelta(days=i), [10.0 + i] * 24) for i in range(1, 8)]
        days += [(today, [9999.0] * 24), (tomorrow, [-9999.0] * 24)]
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            minmax = json.loads((Path(d) / "minmax_omie.data").read_text())
            self.assertEqual(minmax["min"], 11.0)
            self.assertEqual(minmax["max"], 17.0)

    def test_minmax_handles_empty_history(self):
        """If the past week isn't in the response, write zeros rather than crash."""
        today = dt.date.today()
        days = [(today, [42.0] * 24)]     # only today, no history
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            minmax = json.loads((Path(d) / "minmax_omie.data").read_text())
            self.assertEqual(minmax, {"min": 0.0, "max": 0.0})


# --------------------------------------------------------------------------
# Suppliers
# --------------------------------------------------------------------------

class TestSuppliers(unittest.TestCase):
    def test_dataset_shape(self):
        data = pw.build_suppliers_dataset()
        self.assertEqual(len(data), 5)
        self.assertIn("Luzboa", data)
        self.assertIn("EDP Comercial", data)
        for name, props in data.items():
            self.assertIn("id", props)
            self.assertIn("margin", props)
            self.assertGreater(props["margin"], 0)

    def test_ids_are_unique_and_1_to_5(self):
        data = pw.build_suppliers_dataset()
        ids = sorted(props["id"] for props in data.values())
        self.assertEqual(ids, [1, 2, 3, 4, 5])

    def test_margins_are_midpoints(self):
        data = pw.build_suppliers_dataset()
        # EDP Comercial: (0.0120 + 0.0180) / 2 = 0.0150
        self.assertAlmostEqual(data["EDP Comercial"]["margin"], 0.015)
        # Luzboa: (0.0050 + 0.0080) / 2 = 0.00650
        self.assertAlmostEqual(data["Luzboa"]["margin"], 0.00650)

    def test_build_returns_fresh_dict(self):
        """Mutations to the returned dict must not leak into SUPPLIERS."""
        data = pw.build_suppliers_dataset()
        data["Luzboa"]["margin"] = 999.0
        self.assertNotEqual(pw.SUPPLIERS["Luzboa"]["margin"], 999.0)

    def test_validate_accepts_generated_dataset(self):
        pw.validate_suppliers_dataset(pw.build_suppliers_dataset())

    def test_validate_rejects_empty(self):
        with self.assertRaises(AssertionError):
            pw.validate_suppliers_dataset({})

    def test_validate_rejects_duplicate_ids(self):
        bad = {
            "A": {"id": 1, "margin": 0.01},
            "B": {"id": 1, "margin": 0.02},   # duplicate id
        }
        with self.assertRaises(AssertionError):
            pw.validate_suppliers_dataset(bad)

    def test_validate_rejects_implausible_margin(self):
        bad = {"X": {"id": 1, "margin": 5.0}}   # 5 EUR/kWh would be insane
        with self.assertRaises(AssertionError):
            pw.validate_suppliers_dataset(bad)

    def test_write_suppliers_produces_valid_file(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            self.assertTrue(pw.write_suppliers(cfg))
            data = json.loads((Path(d) / "suppliers.data").read_text())
            pw.validate_suppliers_dataset(data)
            # Round-trip also preserves the 5 entries
            self.assertEqual(len(data), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)