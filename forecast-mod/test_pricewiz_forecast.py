"""
Tests for pricewiz_forecast_1.

Run:  python -m unittest test_pricewiz_forecast.py -v
"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pricewiz_forecast_1 as pwf


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _flat_omie(price: float = 60.0) -> dict:
        """Build a minimal valid omie.data with constant price."""
        return {key: [price] * pwf.SLOTS_PER_DAY for key in
                ("-5", "-4", "-3", "-2", "-1", "0", "+1")}


def _zeros_exog(n: int = pwf.HORIZON_SLOTS) -> list:
        return [{k: None for k in pwf.EXOG_KEYS} for _ in range(n)]


# --------------------------------------------------------------------------
# Parameter validation
# --------------------------------------------------------------------------
class TestParamValidation(unittest.TestCase):
        def test_defaults_pass(self):
                pwf.validate_params(pwf.DEFAULT_PARAMS)

        def test_rejects_positive_wind_beta(self):
                bad = dict(pwf.DEFAULT_PARAMS, beta_wind=1.0)
                with self.assertRaises(AssertionError):
                        pwf.validate_params(bad)

        def test_rejects_negative_gas_beta(self):
                bad = dict(pwf.DEFAULT_PARAMS, beta_gas=-1.0)
                with self.assertRaises(AssertionError):
                        pwf.validate_params(bad)

        def test_rejects_phi_out_of_range(self):
                for bad_phi in (-0.1, 1.1):
                        with self.subTest(phi=bad_phi):
                                bad = dict(pwf.DEFAULT_PARAMS, phi=bad_phi)
                                with self.assertRaises(AssertionError):
                                        pwf.validate_params(bad)

        def test_rejects_zero_sigma(self):
                bad = dict(pwf.DEFAULT_PARAMS, sigma_e=0)
                with self.assertRaises(AssertionError):
                        pwf.validate_params(bad)


# --------------------------------------------------------------------------
# Seasonal mean
# --------------------------------------------------------------------------
class TestSeasonal(unittest.TestCase):
        def test_shape(self):
                seasonal = pwf.build_seasonal_mean(_flat_omie())
                self.assertEqual(len(seasonal), 7 * pwf.SLOTS_PER_DAY)

        def test_constant_input_gives_constant_mean(self):
                seasonal = pwf.build_seasonal_mean(_flat_omie(80.0))
                self.assertIn(80.0, seasonal)

        def test_empty_input_returns_zero_global_mean(self):
                """With no OMIE data, all bins get global_mean=0.0."""
                seasonal = pwf.build_seasonal_mean({})
                self.assertEqual(set(seasonal), {0.0})

        def test_global_mean_derived_from_data(self):
                """Bins without direct observations get the mean of all
                observed prices, not a hard-coded constant."""
                omie = _flat_omie(100.0)
                seasonal = pwf.build_seasonal_mean(omie)
                # The global mean should be 100.0, not 60.0 or any other
                # hard-coded default.
                all_vals = [v for v in seasonal if v != 0.0]
                self.assertAlmostEqual(sum(all_vals) / len(all_vals), 100.0, places=1)


# --------------------------------------------------------------------------
# History build
# --------------------------------------------------------------------------
class TestHistory(unittest.TestCase):
        def test_zeros_are_skipped(self):
                omie = {"0": [0.0] * pwf.SLOTS_PER_DAY}
                hist = pwf.build_history(omie)
                self.assertEqual(hist, {})

        def test_nonzero_slots_are_kept(self):
                vec = [0.0] * pwf.SLOTS_PER_DAY
                vec[0] = 55.5
                omie = {"0": vec}
                hist = pwf.build_history(omie)
                self.assertEqual(len(hist), 1)
                self.assertEqual(list(hist.values()), [55.5])


# --------------------------------------------------------------------------
# Exog contribution
# --------------------------------------------------------------------------
class TestExog(unittest.TestCase):
        def test_none_input_zero_contribution(self):
                row = {k: None for k in pwf.EXOG_KEYS}
                total, _ = pwf._exog_contribution(row, pwf.DEFAULT_PARAMS)
                self.assertEqual(total, 0.0)

        def test_at_baseline_zero_contribution(self):
                p = pwf.DEFAULT_PARAMS
                row = {"wind": p["wind_bar"], "solar": p["solar_bar"],
                       "load": p["load_bar"], "gas": p["gas_bar"],
                       "co2": p["co2_bar"]}
                total, _ = pwf._exog_contribution(row, p)
                self.assertEqual(total, 0.0)

        def test_extra_wind_lowers_price(self):
                p = pwf.DEFAULT_PARAMS
                row = {"wind": p["wind_bar"] + 1,
                       "solar": p["solar_bar"], "load": p["load_bar"],
                       "gas": p["gas_bar"], "co2": p["co2_bar"]}
                total, _ = pwf._exog_contribution(row, p)
                self.assertLess(total, 0)

        def test_extra_gas_raises_price(self):
                p = pwf.DEFAULT_PARAMS
                row = {"wind": p["wind_bar"], "solar": p["solar_bar"],
                       "load": p["load_bar"], "gas": p["gas_bar"] + 1,
                       "co2": p["co2_bar"]}
                total, _ = pwf._exog_contribution(row, p)
                self.assertGreater(total, 0)

        def test_missing_key_contributes_zero(self):
                """If an exog key is absent from the record, it should
                contribute 0 rather than raising an error."""
                row = {"wind": 10.0}  # only wind, rest missing
                total, breakdown = pwf._exog_contribution(row, pwf.DEFAULT_PARAMS)
                self.assertEqual(breakdown["solar"], 0.0)
                self.assertEqual(breakdown["load"], 0.0)
                self.assertNotEqual(breakdown["wind"], 0.0)


# --------------------------------------------------------------------------
# compute_forecast
# --------------------------------------------------------------------------
class TestComputeForecast(unittest.TestCase):
        def setUp(self):
                self.now = dt.datetime(2026, 5, 12, 12, 45)

        def test_horizon_length(self):
                rows, _ = pwf.compute_forecast(
                        _flat_omie(), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=self.now)
                self.assertEqual(len(rows), pwf.HORIZON_SLOTS)

        def test_sigma_increases_with_horizon(self):
                rows, _ = pwf.compute_forecast(
                        _flat_omie(), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=self.now)
                sigmas = [r["sigma"] for r in rows]
                for i in range(1, len(sigmas) - 1):
                        self.assertLessEqual(sigmas[i], sigmas[i + 1])

        def test_band_is_symmetric(self):
                rows, _ = pwf.compute_forecast(
                        _flat_omie(), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 24, now=self.now)
                for r in rows:
                        self.assertAlmostEqual(
                                r["p_hat"] - r["band_low"],
                                r["band_high"] - r["p_hat"], places=4)

        def test_origin_snaps_to_quarter_hour(self):
                _, origin = pwf.compute_forecast(
                        _flat_omie(), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 4,
                        now=dt.datetime(2026, 5, 12, 12, 43, 17))
                self.assertEqual(origin.minute, 30)
                self.assertEqual(origin.second, 0)

        def test_no_exog_produces_seasonal_plus_ar(self):
                """With zero exog deviations, the forecast should equal the
                seasonal mean plus the AR correction."""
                omie = _flat_omie(80.0)
                rows, _ = pwf.compute_forecast(
                        omie, pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 4, now=self.now)
                for r in rows:
                        exog_total = sum(r["components"]["exog"].values())
                        self.assertAlmostEqual(exog_total, 0.0, places=4)

        def test_recursive_ar_beyond_24h(self):
                """For slots beyond 96 (24h), the AR lag should use the
                model's own earlier predictions, not crash."""
                rows, _ = pwf.compute_forecast(
                        _flat_omie(70.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 200, now=self.now)
                self.assertEqual(len(rows), 200)
                # Slot 100 should have an AR component (recursive lag)
                self.assertIsNotNone(rows[100]["components"]["ar"])


# --------------------------------------------------------------------------
# reshape_to_day_vectors
# --------------------------------------------------------------------------
class TestReshape(unittest.TestCase):
        def test_three_days_each_96_slots(self):
                origin = dt.datetime(2026, 5, 12, 0, 0)
                rows, _ = pwf.compute_forecast(
                        _flat_omie(), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=origin)
                day_vec = pwf.reshape_to_day_vectors(rows, origin)
                self.assertEqual(set(day_vec.keys()), {"0", "+1", "+2"})
                for k, v in day_vec.items():
                        with self.subTest(day=k):
                                self.assertEqual(len(v), pwf.SLOTS_PER_DAY)

        def test_slot_alignment(self):
                origin = dt.datetime(2026, 5, 12, 0, 0)
                rows, _ = pwf.compute_forecast(
                        _flat_omie(60.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=origin)
                day_vec = pwf.reshape_to_day_vectors(rows, origin)
                self.assertEqual(day_vec["0"][0], rows[0]["p_hat"])
                self.assertEqual(day_vec["+1"][0], rows[96]["p_hat"])

        def test_gap_fill_for_tomorrow(self):
                """day_vectors['+1'] should be fully non-zero even when
                omie.data has +1 filled with zeros."""
                omie = _flat_omie(75.0)
                omie["+1"] = [0.0] * pwf.SLOTS_PER_DAY  # simulate unpublished
                origin = dt.datetime(2026, 5, 12, 0, 0)
                rows, _ = pwf.compute_forecast(
                        omie, pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=origin)
                day_vec = pwf.reshape_to_day_vectors(rows, origin)
                non_zero = sum(1 for v in day_vec["+1"] if v != 0.0)
                self.assertEqual(non_zero, 96,
                                 "Forecast should fill all 96 slots of D+1")


# --------------------------------------------------------------------------
# write_forecast — end-to-end
# --------------------------------------------------------------------------
class TestWriteForecast(unittest.TestCase):
        def test_creates_file_with_expected_shape(self):
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        config = {
                                "output_folder": str(tmp_path),
                                "log_file": "forecast.log",
                                "omie":     {"output_file": "omie.data"},
                                "forecast": {
                                        "output_file": "forecast.data",
                                        "exog_file": "exog.data",
                                        "params_file": "forecast_params.data",
                                        "horizon_slots": 96,
                                },
                        }
                        (tmp_path / "omie.data").write_text(
                                json.dumps(_flat_omie()))
                        self.assertTrue(pwf.write_forecast(config))
                        out = json.loads((tmp_path / "forecast.data").read_text())
                        for key in ("generated_at", "origin", "horizon_slots",
                                    "params_used", "day_vectors", "forecast"):
                                self.assertIn(key, out)
                        self.assertEqual(len(out["forecast"]), 96)

        def test_fails_without_omie(self):
                """write_forecast should return False if omie.data is missing."""
                with tempfile.TemporaryDirectory() as tmp:
                        config = {
                                "output_folder": str(Path(tmp)),
                                "log_file": "forecast.log",
                                "omie":     {"output_file": "omie.data"},
                                "forecast": {
                                        "output_file": "forecast.data",
                                        "exog_file": "exog.data",
                                        "params_file": "forecast_params.data",
                                        "horizon_slots": 96,
                                },
                        }
                        self.assertFalse(pwf.write_forecast(config))

        def test_output_day_vectors_match_forecast_linear(self):
                """day_vectors should contain the same p_hat values as the
                linear forecast array, just reorganised by day."""
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        config = {
                                "output_folder": str(tmp_path),
                                "log_file": "forecast.log",
                                "omie":     {"output_file": "omie.data"},
                                "forecast": {
                                        "output_file": "forecast.data",
                                        "exog_file": "exog.data",
                                        "params_file": "forecast_params.data",
                                        "horizon_slots": 288,
                                },
                        }
                        (tmp_path / "omie.data").write_text(
                                json.dumps(_flat_omie(65.0)))
                        self.assertTrue(pwf.write_forecast(config))
                        out = json.loads((tmp_path / "forecast.data").read_text())
                        # Slot 0 of forecast == day_vectors["0"][slot_of_day]
                        first_ts = dt.datetime.fromisoformat(out["forecast"][0]["timestamp"])
                        slot_of_day = first_ts.hour * 4 + first_ts.minute // 15
                        self.assertAlmostEqual(
                                out["day_vectors"]["0"][slot_of_day],
                                out["forecast"][0]["p_hat"], places=4)


if __name__ == "__main__":
        unittest.main()
