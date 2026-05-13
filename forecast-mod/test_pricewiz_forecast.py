"""
Tests for pricewiz_forecast.

Run:  python -m unittest test_pricewiz_forecast.py -v
"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pricewiz_forecast as pwf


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
                # At least some bins must hit the constant; bins not touched by
                # the rolling 7-day window keep the default (60.0).
                self.assertIn(80.0, seasonal)

        def test_empty_input_falls_back_to_default(self):
                seasonal = pwf.build_seasonal_mean({})
                self.assertEqual(set(seasonal), {60.0})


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
                       "co2": p["co2_bar"], "reservoir": p["res_bar"]}
                total, _ = pwf._exog_contribution(row, p)
                self.assertEqual(total, 0.0)

        def test_extra_wind_lowers_price(self):
                p = pwf.DEFAULT_PARAMS
                row = {"wind": p["wind_bar"] + 1,
                       "solar": p["solar_bar"], "load": p["load_bar"],
                       "gas": p["gas_bar"], "co2": p["co2_bar"],
                       "reservoir": p["res_bar"]}
                total, _ = pwf._exog_contribution(row, p)
                self.assertLess(total, 0)

        def test_extra_gas_raises_price(self):
                p = pwf.DEFAULT_PARAMS
                row = {"wind": p["wind_bar"], "solar": p["solar_bar"],
                       "load": p["load_bar"], "gas": p["gas_bar"] + 1,
                       "co2": p["co2_bar"], "reservoir": p["res_bar"]}
                total, _ = pwf._exog_contribution(row, p)
                self.assertGreater(total, 0)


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
                # Strictly monotonic except at the boundary where MAX(1, h+1)
                # holds slot 0 and slot 1 at the same effective h.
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
                # First slot of day "0" matches slot 0 of the linear forecast
                self.assertEqual(day_vec["0"][0], rows[0]["p_hat"])
                # Slot 96 (start of D+1) matches index 0 of day "+1"
                self.assertEqual(day_vec["+1"][0], rows[96]["p_hat"])


# --------------------------------------------------------------------------
# write_forecast — end-to-end
# --------------------------------------------------------------------------
class TestWriteForecast(unittest.TestCase):
        def test_creates_file_with_expected_shape(self):
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        # Build a minimal config + omie.data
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


if __name__ == "__main__":
        unittest.main()
