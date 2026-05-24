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

    def test_96_input_is_passed_through_one_to_one(self):
        """15-minute OMIE data (96 values) must NOT be quadruplicated."""
        prices = [float(i) for i in range(96)]
        out = pw._hourly_to_96_slots(prices)
        self.assertEqual(out, prices)                       # 1:1, unchanged
        # Regression guard: the old code turned this into [0,0,0,0,1,1,1,1,…]
        self.assertNotEqual(out[0:4], [0.0] * 4)

    def test_15min_dst_days_padded_and_truncated(self):
        # Spring-forward 15-min day: 92 values → pad to 96 (no ×4).
        out = pw._hourly_to_96_slots([float(i) for i in range(92)])
        self.assertEqual(len(out), 96)
        self.assertEqual(out[:92], [float(i) for i in range(92)])
        self.assertEqual(out[-1], 91.0)
        # Fall-back 15-min day: 100 values → truncate to 96 (no ×4).
        out = pw._hourly_to_96_slots([float(i) for i in range(100)])
        self.assertEqual(out, [float(i) for i in range(96)])


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

class TestConfig(unittest.TestCase):
    def test_defaults_when_no_file(self):
        cfg = pw.load_config(Path("/nonexistent/nowhere.json"))
        self.assertEqual(cfg["omie"]["output_file"], "omie.data")
        self.assertEqual(cfg["company"]["output_file"], "comp.data")

    def test_user_config_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            cfg_path = Path(d) / "cfg.json"
            cfg_path.write_text(json.dumps({
                "output_folder": "/tmp/somewhere",
                "company": {"output_file": "alt.data"},
            }))
            cfg = pw.load_config(cfg_path)
            self.assertEqual(cfg["output_folder"], "/tmp/somewhere")
            self.assertEqual(cfg["company"]["output_file"], "alt.data")
            # Unspecified keys fall back to defaults
            self.assertEqual(cfg["omie"]["output_file"], "omie.data")
            self.assertEqual(cfg["erse"]["output_file"], "erse.data")

    def test_malformed_file_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            cfg_path = Path(d) / "bad.json"
            cfg_path.write_text("{ not valid json")
            cfg = pw.load_config(cfg_path)
            self.assertEqual(cfg, pw._merged(pw.DEFAULT_CONFIG, {}))

    def test_merged_does_not_mutate_defaults(self):
        pw._merged(pw.DEFAULT_CONFIG, {"company": {"output_file": "x.data"}})
        self.assertEqual(pw.DEFAULT_CONFIG["company"]["output_file"], "comp.data")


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

    def _full_window(self):
        """Build a fake DF covering 7 days history + today + tomorrow."""
        today    = dt.date.today()
        tomorrow = today + dt.timedelta(days=1)
        days = [(today - dt.timedelta(days=i), [10.0 + i] * 24) for i in range(1, 8)]
        days += [(today, [50.0] * 24), (tomorrow, [60.0] * 24)]
        return _fake_df(days), today, tomorrow

    def test_omie_data_is_a_7_key_window(self):
        df, _, _ = self._full_window()
        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            window = json.loads((Path(d) / "omie.data").read_text())
            self.assertEqual(
                set(window.keys()),
                {"-5", "-4", "-3", "-2", "-1", "0", "+1"},
            )
            for k, v in window.items():
                self.assertEqual(len(v), 96, f"day {k} has {len(v)} slots")

    def test_offsets_map_to_correct_dates(self):
        df, _, _ = self._full_window()
        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            window = json.loads((Path(d) / "omie.data").read_text())
            # Today's prices were [50.0]*24 → all slots in "0" should be 50.0
            self.assertTrue(all(v == 50.0 for v in window["0"]))
            # Tomorrow [60.0]*24 → "+1"
            self.assertTrue(all(v == 60.0 for v in window["+1"]))
            # -1 was day-1 of history, [10+1]*24 = [11.0]
            self.assertTrue(all(v == 11.0 for v in window["-1"]))
            # -5 was day-5 of history, [10+5]*24 = [15.0]
            self.assertTrue(all(v == 15.0 for v in window["-5"]))

    def test_missing_history_day_is_zero_filled(self):
        today = dt.date.today()
        # Drop day-3 from history
        days = [(today - dt.timedelta(days=i), [10.0 + i] * 24)
                for i in (1, 2, 4, 5, 6, 7)]
        days += [(today, [50.0] * 24),
                 (today + dt.timedelta(days=1), [60.0] * 24)]
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            window = json.loads((Path(d) / "omie.data").read_text())
            self.assertEqual(window["-3"], [0.0] * 96)
            # Surrounding days remain real
            self.assertTrue(all(v == 12.0 for v in window["-2"]))
            self.assertTrue(all(v == 14.0 for v in window["-4"]))

    def test_tomorrow_zero_fills_when_missing(self):
        today = dt.date.today()
        days = [(today - dt.timedelta(days=i), [20.0] * 24) for i in range(1, 8)]
        days += [(today, [30.0] * 24)]
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertTrue(pw.write_omie(cfg))

            window = json.loads((Path(d) / "omie.data").read_text())
            self.assertEqual(window["+1"], [0.0] * 96)
            # Today still has data
            self.assertTrue(all(v == 30.0 for v in window["0"]))

    def test_today_missing_is_fatal(self):
        today = dt.date.today()
        days = [(today - dt.timedelta(days=i), [20.0] * 24) for i in range(1, 8)]
        df = _fake_df(days)

        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            with patch.object(pw, "_fetch_omie_window", return_value=df):
                self.assertFalse(pw.write_omie(cfg))
            self.assertFalse((Path(d) / "omie.data").exists())


# --------------------------------------------------------------------------
# Company tariffs
# --------------------------------------------------------------------------

class TestCompany(unittest.TestCase):
    EXPECTED_CYCLES = {"SIMPLE", "BI-PEAK", "BI-VALLEY",
                       "TRI-PEAK", "TRI-SHOULDER", "TRI-VALLEY"}
    EXPECTED_SUPPLIERS = {"Alfa Energia", "Coopérnico", "EDP Comercial",
                          "Endesa", "Galp", "Goldenergy", "Iberdrola",
                          "MEO Energia", "Repsol", "SU Eletricidade"}

    def test_dataset_shape(self):
        data = pw.build_company_dataset()
        self.assertEqual(len(data), 10)
        self.assertEqual(set(data.keys()), self.EXPECTED_SUPPLIERS)
        for name, row in data.items():
            self.assertEqual(set(row.keys()), self.EXPECTED_CYCLES)

    def test_values_are_strings(self):
        data = pw.build_company_dataset()
        for name, row in data.items():
            for cycle, val in row.items():
                self.assertIsInstance(val, str, f"{name}/{cycle}")
                # Must parse as a positive float
                self.assertGreater(float(val), 0)

    def test_supplier_ordering_by_price(self):
        """Cheaper suppliers must have lower SIMPLE rates than pricier ones."""
        data = pw.build_company_dataset()
        order = ["Alfa Energia", "SU Eletricidade", "Coopérnico", "Galp",
                 "Goldenergy", "Repsol", "Iberdrola", "Endesa",
                 "EDP Comercial", "MEO Energia"]
        rates = [float(data[n]["SIMPLE"]) for n in order]
        self.assertEqual(rates, sorted(rates),
                         "SIMPLE rates should be non-decreasing in supplier order")

    def test_cycle_relationships(self):
        """Within one supplier: VALLEY < SIMPLE < SHOULDER < PEAK."""
        data = pw.build_company_dataset()
        for name, row in data.items():
            simple = float(row["SIMPLE"])
            self.assertLess(float(row["BI-VALLEY"]),  simple, f"{name} BI-VALLEY")
            self.assertLess(float(row["TRI-VALLEY"]), simple, f"{name} TRI-VALLEY")
            self.assertGreater(float(row["BI-PEAK"]),      simple, f"{name} BI-PEAK")
            self.assertGreater(float(row["TRI-PEAK"]),     simple, f"{name} TRI-PEAK")
            self.assertGreater(float(row["TRI-SHOULDER"]), simple, f"{name} TRI-SHOULDER")
            # Tri peak should be the most expensive
            self.assertGreater(float(row["TRI-PEAK"]), float(row["BI-PEAK"]),
                               f"{name} TRI-PEAK should exceed BI-PEAK")

    def test_string_format_keeps_precision(self):
        """Values are formatted with 4 decimals for display stability."""
        data = pw.build_company_dataset()
        for name, row in data.items():
            for cycle, val in row.items():
                # 4 decimal places after the dot
                self.assertRegex(val, r"^\d+\.\d{4}$",
                                 f"{name}/{cycle} = {val!r}")

    def test_validate_accepts_generated_dataset(self):
        pw.validate_company_dataset(pw.build_company_dataset())

    def test_validate_rejects_empty(self):
        with self.assertRaises(AssertionError):
            pw.validate_company_dataset({})

    def test_validate_rejects_missing_cycle(self):
        bad = pw.build_company_dataset()
        del bad["Alfa Energia"]["TRI-PEAK"]
        with self.assertRaises(AssertionError):
            pw.validate_company_dataset(bad)

    def test_validate_rejects_non_string_value(self):
        bad = pw.build_company_dataset()
        bad["Alfa Energia"]["SIMPLE"] = 0.149       # number, not string
        with self.assertRaises(AssertionError):
            pw.validate_company_dataset(bad)

    def test_validate_rejects_unparseable_value(self):
        bad = pw.build_company_dataset()
        bad["Alfa Energia"]["SIMPLE"] = "not a number"
        with self.assertRaises(AssertionError):
            pw.validate_company_dataset(bad)

    def test_validate_rejects_implausible_value(self):
        bad = pw.build_company_dataset()
        bad["Alfa Energia"]["SIMPLE"] = "5.0000"    # 5 EUR/kWh = absurd
        with self.assertRaises(AssertionError):
            pw.validate_company_dataset(bad)

    def test_write_company_produces_valid_file(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {"output_folder": d})
            self.assertTrue(pw.write_company(cfg))
            data = json.loads((Path(d) / "comp.data").read_text())
            pw.validate_company_dataset(data)
            self.assertEqual(len(data), 10)


# --------------------------------------------------------------------------
# OMIE raw-file parser  (15-minute market regression)
# --------------------------------------------------------------------------

FIXTURE_16 = Path(__file__).resolve().parent / "test_data" / "omie_2026_05_16.txt"


class TestOMIEUrl(unittest.TestCase):
    def test_url_matches_omie_layout(self):
        url = pw._omie_url(dt.date(2026, 5, 16))
        self.assertTrue(url.startswith("https://www.omie.es/"))
        self.assertTrue(
            url.endswith("AGNO_2026/MES_05/TXT/"
                         "INT_PBC_EV_H_1_16_05_2026_16_05_2026.TXT"),
            url)

    def test_url_zero_pads_day_and_month(self):
        url = pw._omie_url(dt.date(2026, 1, 7))
        self.assertIn("MES_01", url)
        self.assertIn("INT_PBC_EV_H_1_07_01_2026_07_01_2026.TXT", url)


class TestOMIERawParser(unittest.TestCase):
    """Parse the real OMIE file for 2026-05-16 (15-minute market)."""

    @classmethod
    def setUpClass(cls):
        cls.text = FIXTURE_16.read_text(encoding="latin-1")
        cls.pt = pw._parse_price_row(cls.text, pw.OMIE_PT_PREFIX)
        cls.es = pw._parse_price_row(cls.text, pw.OMIE_ES_PREFIX)

    def test_fixture_is_15_minute_resolution(self):
        self.assertEqual(len(self.pt), 96)      # not 24 — quarter-hourly
        self.assertEqual(len(self.es), 96)

    def test_pt_values_match_omie_website(self):
        # Spot-checks straight off the OMIE site for 16/05/2026 (PT).
        self.assertAlmostEqual(self.pt[0], 86.30, places=2)    # 00:00–00:15
        self.assertAlmostEqual(self.pt[95], 94.94, places=2)   # 23:45–24:00
        self.assertAlmostEqual(min(self.pt), -1.00, places=2)  # negative midday
        self.assertAlmostEqual(max(self.pt), 113.69, places=2)  # evening peak

    def test_pt_and_es_diverge(self):
        # Iberian split: PT ≠ ES in the solar hours — proves we read the
        # Portuguese row, not the Spanish one.
        self.assertNotEqual(self.pt, self.es)

    def test_missing_label_returns_none(self):
        self.assertIsNone(pw._parse_price_row(self.text, "No such row"))

    def test_end_to_end_no_quadruplication(self):
        """The bug your forecast-mod colleagues hit: 96 real values must
        survive to omie.data 1:1, not become 24 smeared ×4."""
        slots = pw._hourly_to_96_slots(self.pt)
        self.assertEqual(slots, self.pt)
        # First hour really varies quarter-to-quarter (was [86.3]*4 when broken)
        self.assertEqual(slots[0:4], [86.30, 84.50, 71.94, 68.78])
        # Old bug produced a flat ~70 €/MWh day; real day swings negative.
        self.assertLess(min(slots), 0.0)
        self.assertGreater(max(slots), 110.0)


class TestFetchOmieWindowParsing(unittest.TestCase):
    """_fetch_omie_window with the network call stubbed by the fixture."""

    def test_window_dataframe_has_96_hour_columns(self):
        text = FIXTURE_16.read_text(encoding="latin-1")
        with patch.object(pw, "_download_omie_txt", return_value=text):
            df = pw._fetch_omie_window(dt.date(2026, 5, 16), dt.date(2026, 5, 16))
        self.assertIsNotNone(df)
        df_pt = df[df["CONCEPT"] == "PRICE_PT"]
        self.assertEqual(len(df_pt), 1)
        self.assertIn("H96", df.columns)        # 96 quarter-hour columns
        day = pw._extract_day(df_pt, dt.date(2026, 5, 16))
        self.assertEqual(len(day), 96)
        self.assertAlmostEqual(day[0], 86.30, places=2)
        self.assertAlmostEqual(day[95], 94.94, places=2)

    def test_no_data_returns_none(self):
        with patch.object(pw, "_download_omie_txt", return_value=None):
            df = pw._fetch_omie_window(dt.date(2026, 5, 16), dt.date(2026, 5, 16))
        self.assertIsNone(df)


# --------------------------------------------------------------------------
# Consumption profile (E-REDES)
# --------------------------------------------------------------------------

def _day_labels():
    """The 96 quarter-hour *end* labels of an ordinary day: 00:15..24:00."""
    out = []
    for end in range(15, 24 * 60 + 1, 15):
        out.append(f"{end // 60:02d}:{end % 60:02d}")
    return out


def _profile_rows(day, labels, base=0.01):
    """Synthesise (date, end-label, consumption) rows for one day."""
    return [(day, lbl, round(base * (i + 1), 7))
            for i, lbl in enumerate(labels)]


class TestProfileSlots(unittest.TestCase):
    def test_end_label_maps_to_start_slot(self):
        self.assertEqual(pw._profile_slot("00:15"), 0)    # first slot
        self.assertEqual(pw._profile_slot("00:30"), 1)
        self.assertEqual(pw._profile_slot("12:00"), 47)
        self.assertEqual(pw._profile_slot("24:00"), 95)   # last slot

    def test_out_of_range_returns_none(self):
        self.assertIsNone(pw._profile_slot("00:00"))      # end 00:00 -> slot -1
        self.assertIsNone(pw._profile_slot("25:00"))

    def test_repeated_hour_label_strips_suffix(self):
        # Fall-back "01:00a" parses like "01:00" for slot purposes.
        self.assertEqual(pw._profile_slot("01:00a"), pw._profile_slot("01:00"))

    def test_interval_label_recognition(self):
        self.assertTrue(pw._is_interval_label("00:15"))
        self.assertTrue(pw._is_interval_label("01:30a"))   # repeated hour
        self.assertFalse(pw._is_interval_label("noon"))
        self.assertFalse(pw._is_interval_label(0.05))
        self.assertTrue(pw._is_repeated_interval("01:00a"))
        self.assertFalse(pw._is_repeated_interval("01:00"))


class TestBuildProfileDataset(unittest.TestCase):
    def test_ordinary_day_is_96_slots_keyed_dd_mm_yyyy(self):
        day = dt.date(2026, 1, 1)
        data = pw.build_profile_dataset(_profile_rows(day, _day_labels()))
        self.assertEqual(list(data), ["01/01/2026"])
        vec = data["01/01/2026"]
        self.assertEqual(len(vec), pw.SLOTS_PER_DAY)
        self.assertEqual(vec[0], 0.01)        # 00:15 -> slot 0
        self.assertEqual(vec[95], round(0.01 * 96, 7))   # 24:00 -> slot 95
        pw.validate_profile_dataset(data)

    def test_spring_forward_gap_is_filled_to_96(self):
        # Skip the 01:00-02:00 local hour the way the workbook does: end
        # labels jump 00:45 -> 02:00, leaving start-slots 3..6 empty.
        day = dt.date(2026, 3, 29)
        labels = [lbl for lbl in _day_labels()
                  if not lbl.startswith("01:")]      # drop the missing hour
        data = pw.build_profile_dataset(_profile_rows(day, labels))
        vec = data["29/03/2026"]
        self.assertEqual(len(vec), pw.SLOTS_PER_DAY)
        self.assertTrue(all(isinstance(v, (int, float)) for v in vec))
        # Slots 3..6 forward-fill slot 2's value (00:45 -> slot 2).
        self.assertEqual(vec[3], vec[2])
        self.assertEqual(vec[6], vec[2])
        pw.validate_profile_dataset(data)

    def test_fall_back_repeated_hour_is_dropped(self):
        day = dt.date(2026, 10, 25)
        labels = _day_labels()
        rows = _profile_rows(day, labels)
        # Inject the repeated 01:00a..01:45a hour with a sentinel value that
        # must NOT survive into the civil-grid vector.
        repeats = [(day, f"01:{m:02d}a", 9.99) for m in (0, 15, 30, 45)]
        data = pw.build_profile_dataset(rows + repeats)
        vec = data["25/10/2026"]
        self.assertEqual(len(vec), pw.SLOTS_PER_DAY)
        self.assertNotIn(9.99, vec)

    def test_gap_fill_counts_filled_slots(self):
        vec = [None, 1.0, None, None, 2.0, None]
        filled = pw._fill_profile_gaps(vec)
        self.assertEqual(vec, [1.0, 1.0, 1.0, 1.0, 2.0, 2.0])
        self.assertEqual(filled, 4)


class TestValidateProfileDataset(unittest.TestCase):
    def setUp(self):
        self.good = pw.build_profile_dataset(
            _profile_rows(dt.date(2026, 1, 1), _day_labels()))

    def test_accepts_generated_dataset(self):
        pw.validate_profile_dataset(self.good)        # must not raise

    def test_rejects_empty(self):
        with self.assertRaises(AssertionError):
            pw.validate_profile_dataset({})

    def test_rejects_wrong_length(self):
        bad = {"01/01/2026": [0.0] * 95}
        with self.assertRaises(AssertionError):
            pw.validate_profile_dataset(bad)

    def test_rejects_bad_key(self):
        bad = {"2026-01-01": [0.0] * pw.SLOTS_PER_DAY}
        with self.assertRaises(AssertionError):
            pw.validate_profile_dataset(bad)

    def test_rejects_non_numeric_slot(self):
        bad = pw.build_profile_dataset(
            _profile_rows(dt.date(2026, 1, 1), _day_labels()))
        bad["01/01/2026"][10] = None
        with self.assertRaises(AssertionError):
            pw.validate_profile_dataset(bad)


@unittest.skipUnless(pw.openpyxl is not None, "openpyxl not installed")
class TestWriteProfile(unittest.TestCase):
    def _make_workbook(self, path, days):
        wb = pw.openpyxl.Workbook()
        ws = wb.active
        ws.title = "2026"
        # Mimic the E-REDES header band: the consumption column is found by
        # its "Perfil Consumo" header; an injection column sits beside it.
        ws.append(["Data", None, None, None, None])
        ws.append(["Data", "Data", None, "Perfil Consumo", "Perfil Injeção"])
        for day in days:
            for lbl in _day_labels():
                ts = dt.datetime(day.year, day.month, day.day)
                slot = pw._profile_slot(lbl)
                ws.append([ts, ts, lbl, 0.01 * (slot + 1), 7e-7])
        wb.save(path)

    def test_round_trip_produces_valid_file(self):
        with tempfile.TemporaryDirectory() as d:
            xlsx = Path(d) / "profile_src.xlsx"
            self._make_workbook(xlsx, [dt.date(2026, 1, 1), dt.date(2026, 1, 2)])
            cfg = pw._merged(pw.DEFAULT_CONFIG, {
                "output_folder": d,
                "profile": {"input_file": str(xlsx), "sheet": "2026",
                            "output_file": "profile.data"},
            })
            self.assertTrue(pw.write_profile(cfg))
            data = json.loads((Path(d) / "profile.data").read_text())
            pw.validate_profile_dataset(data)         # round-trip validation
            self.assertEqual(set(data), {"01/01/2026", "02/01/2026"})
            self.assertEqual(data["01/01/2026"][0], 0.01)

    def test_missing_consumo_column_fails_gracefully(self):
        with tempfile.TemporaryDirectory() as d:
            xlsx = Path(d) / "no_consumo.xlsx"
            wb = pw.openpyxl.Workbook()
            ws = wb.active
            ws.title = "2026"
            ws.append(["Data", "Perfil Injeção"])
            ws.append([dt.datetime(2026, 1, 1), 7e-7])
            wb.save(xlsx)
            cfg = pw._merged(pw.DEFAULT_CONFIG, {
                "output_folder": d,
                "profile": {"input_file": str(xlsx), "sheet": "2026",
                            "output_file": "profile.data"},
            })
            self.assertFalse(pw.write_profile(cfg))    # logged, no crash
            self.assertFalse((Path(d) / "profile.data").exists())

    def test_delete_profile_source_removes_workbook(self):
        with tempfile.TemporaryDirectory() as d:
            xlsx = Path(d) / "profile_src.xlsx"
            self._make_workbook(xlsx, [dt.date(2026, 1, 1)])
            cfg = pw._merged(pw.DEFAULT_CONFIG, {
                "output_folder": d,
                "profile": {"input_file": str(xlsx), "sheet": "2026",
                            "output_file": "profile.data"},
            })
            self.assertTrue(pw.write_profile(cfg))
            self.assertTrue(xlsx.exists())             # survives the build
            self.assertTrue(pw.delete_profile_source(cfg))
            self.assertFalse(xlsx.exists())            # gone afterwards
            # Still present: the derived data the workbook fed into.
            self.assertTrue((Path(d) / "profile.data").exists())

    def test_delete_profile_source_absent_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = pw._merged(pw.DEFAULT_CONFIG, {
                "output_folder": d,
                "profile": {"input_file": str(Path(d) / "nope.xlsx"),
                            "sheet": "2026", "output_file": "profile.data"},
            })
            self.assertFalse(pw.delete_profile_source(cfg))   # no file, no raise


class TestDeleteProfileSourceFlag(unittest.TestCase):
    """main() gating: the workbook is deleted only on a successful build."""

    def _cfg_file(self, d, xlsx):
        cfg = {"output_folder": str(d),
               "profile": {"input_file": str(xlsx), "sheet": "2026",
                           "output_file": "profile.data"}}
        path = Path(d) / "config.json"
        path.write_text(json.dumps(cfg), encoding="utf-8")
        return path

    def test_flag_without_profile_run_keeps_source(self):
        # --company-only + --delete-profile-source: profile never runs, so the
        # (here merely sentinel) source path must not be touched.
        with tempfile.TemporaryDirectory() as d:
            xlsx = Path(d) / "keep.xlsx"
            xlsx.write_text("not really xlsx", encoding="utf-8")
            cfg_path = self._cfg_file(d, xlsx)
            with patch.object(pw, "delete_profile_source") as del_mock:
                with self.assertRaises(SystemExit):
                    pw.main(["--company-only", "--delete-profile-source",
                             "--config", str(cfg_path)])
            del_mock.assert_not_called()
            self.assertTrue(xlsx.exists())

    def test_flag_skips_delete_when_profile_fails(self):
        # Force write_profile to fail; the source must survive.
        with tempfile.TemporaryDirectory() as d:
            xlsx = Path(d) / "keep.xlsx"
            xlsx.write_text("x", encoding="utf-8")
            cfg_path = self._cfg_file(d, xlsx)
            with patch.object(pw, "write_profile", return_value=False), \
                 patch.object(pw, "delete_profile_source") as del_mock:
                with self.assertRaises(SystemExit):
                    pw.main(["--profile-only", "--delete-profile-source",
                             "--config", str(cfg_path)])
            del_mock.assert_not_called()

    def test_flag_deletes_after_successful_profile(self):
        with tempfile.TemporaryDirectory() as d:
            xlsx = Path(d) / "keep.xlsx"
            xlsx.write_text("x", encoding="utf-8")
            cfg_path = self._cfg_file(d, xlsx)
            with patch.object(pw, "write_profile", return_value=True), \
                 patch.object(pw, "delete_profile_source") as del_mock:
                with self.assertRaises(SystemExit):
                    pw.main(["--profile-only", "--delete-profile-source",
                             "--config", str(cfg_path)])
            del_mock.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)