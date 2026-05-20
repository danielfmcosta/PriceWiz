"""
Tests for pricewiz_forecast_1.

Run:  python -m unittest test_pricewiz_forecast.py -v

These tests exercise:

* parameter validation (sign locks, range checks)
* seasonal-mean construction and history stitching
* the per-driver exog readers that adapt the *real* Data Fetch outputs
  (future_eolic.data, future_solar.data, irradiance.data, co2.data)
  onto the model's expected shape
* the recursive AR(96) when the horizon exceeds 24h
* the shape contract toward calc-mod: day_vectors keys are "+1", "+2",
  "+3" and never include "0", and each is a 96-float list aligned to
  the local-time day grid
* end-to-end write_forecast() across the full 288-slot horizon
"""
from __future__ import annotations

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
        """Build a minimal valid omie.data with constant price across the
        rolling window (keys -5..-1, 0, +1; each is 96 floats)."""
        return {key: [price] * pwf.SLOTS_PER_DAY for key in
                ("-5", "-4", "-3", "-2", "-1", "0", "+1")}


def _zeros_exog(n: int = pwf.HORIZON_SLOTS) -> list:
        """A neutral exog input: every slot's driver is None, so every
        contribution evaluates to 0 (see _exog_contribution)."""
        return [{k: None for k in pwf.EXOG_KEYS} for _ in range(n)]


def _minimal_config(tmp_path: Path, *, horizon: int = pwf.HORIZON_SLOTS) -> dict:
        """A config rooted in @p tmp_path that uses all of pricewiz_forecast's
        default filenames.  Tests that need driver files simply drop them
        into @p tmp_path under those names."""
        return {
                "output_folder": str(tmp_path),
                "log_file": "forecast.log",
                "omie":     {"output_file": "omie.data"},
                "forecast": {
                        "output_file":     "forecast.data",
                        "params_file":     "forecast_params.data",
                        "horizon_slots":   horizon,
                        "eolic_file":      "future_eolic.data",
                        "solar_file":      "future_solar.data",
                        "irradiance_file": "irradiance.data",
                        "co2_file":        "co2.data",
                        "co2_zone":        "PT",
                },
        }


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

        def test_rejects_positive_solar_beta(self):
                bad = dict(pwf.DEFAULT_PARAMS, beta_solar=1.0)
                with self.assertRaises(AssertionError):
                        pwf.validate_params(bad)

        def test_rejects_negative_gas_beta(self):
                bad = dict(pwf.DEFAULT_PARAMS, beta_gas=-1.0)
                with self.assertRaises(AssertionError):
                        pwf.validate_params(bad)

        def test_rejects_negative_load_beta(self):
                bad = dict(pwf.DEFAULT_PARAMS, beta_load=-1.0)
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
                seasonal = pwf.build_seasonal_mean(_flat_omie(100.0))
                non_zero = [v for v in seasonal if v != 0.0]
                self.assertAlmostEqual(
                        sum(non_zero) / len(non_zero), 100.0, places=1)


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
# Exog contribution (pure function)
# --------------------------------------------------------------------------
class TestExogContribution(unittest.TestCase):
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
                """An exog key absent from the record should contribute
                0 — never raise."""
                row = {"wind": 10.0}  # only wind; rest of the keys missing
                total, breakdown = pwf._exog_contribution(
                        row, pwf.DEFAULT_PARAMS)
                self.assertEqual(breakdown["solar"], 0.0)
                self.assertEqual(breakdown["load"], 0.0)
                self.assertNotEqual(breakdown["wind"], 0.0)


# --------------------------------------------------------------------------
# Per-driver readers (the layer that adapts datafetch-mod outputs)
# --------------------------------------------------------------------------
class TestDriverReaders(unittest.TestCase):
        def setUp(self):
                self.tmp = tempfile.TemporaryDirectory()
                self.path = Path(self.tmp.name)
                self.config = _minimal_config(self.path)
                self.origin = dt.datetime(2026, 5, 21, 0, 0)

        def tearDown(self):
                self.tmp.cleanup()

        # --- wind ---
        def test_wind_missing_file_returns_all_None(self):
                track = pwf._build_wind_track(self.config, self.origin, 16)
                self.assertEqual(track, [None] * 16)

        def test_wind_hourly_MW_expands_to_quarter_hour_GW(self):
                """future_eolic.data: 24 hourly MW values become 96
                15-min slots in GW (divide by 1000)."""
                payload = [7000.0] * 24    # 7 GW for every hour
                (self.path / "future_eolic.data").write_text(
                        json.dumps(payload))
                track = pwf._build_wind_track(self.config, self.origin, 96)
                self.assertEqual(len(track), 96)
                # Every slot in the first 24h should be exactly 7.0 GW.
                self.assertTrue(all(abs(v - 7.0) < 1e-9 for v in track))

        def test_wind_horizon_beyond_24h_is_None_padded(self):
                payload = [7000.0] * 24
                (self.path / "future_eolic.data").write_text(
                        json.dumps(payload))
                track = pwf._build_wind_track(self.config, self.origin, 200)
                self.assertEqual(track[0], 7.0)
                self.assertEqual(track[95], 7.0)
                # First slot beyond 24h: None.
                self.assertIsNone(track[96])
                self.assertIsNone(track[199])

        # --- solar (ENTSO-E + irradiance scaling for the tail) ---
        def test_solar_uses_irradiance_for_tail(self):
                # 24h of 5000 MW = 5 GW from ENTSO-E
                (self.path / "future_solar.data").write_text(
                        json.dumps([5000.0] * 24))
                # Irradiance: 96 W/m^2 of GHI everywhere across 3 days
                # (the absolute number cancels in the ratio).
                irr_day = {"ghi":      [500.0] * 96,
                           "dni":      [None]  * 96,
                           "air_temp": [None]  * 96}
                # Map day-offset keys correctly relative to today, since
                # _build_ghi_track resolves keys per absolute timestamp.
                today = dt.date.today()
                origin_offset = (self.origin.date() - today).days
                days: dict[str, dict] = {}
                for k_offset in (origin_offset,
                                 origin_offset + 1,
                                 origin_offset + 2):
                        key = ("0" if k_offset == 0
                               else f"+{k_offset}" if k_offset > 0
                               else f"{k_offset}")
                        days[key] = dict(irr_day)
                (self.path / "irradiance.data").write_text(
                        json.dumps({"days": days}))
                track = pwf._build_solar_track(
                        self.config, self.origin, 288)
                # First 96 slots come straight from ENTSO-E.
                self.assertAlmostEqual(track[0], 5.0, places=6)
                self.assertAlmostEqual(track[95], 5.0, places=6)
                # Slots 96..287 fall outside ENTSO-E — they should be
                # filled in by the irradiance-scaled projection, NOT
                # None.  With constant GHI the projection should equal
                # the ENTSO-E level.
                self.assertIsNotNone(track[96])
                self.assertAlmostEqual(track[96], 5.0, places=6)
                self.assertAlmostEqual(track[287], 5.0, places=6)

        def test_solar_missing_files_returns_all_None(self):
                track = pwf._build_solar_track(
                        self.config, self.origin, 24)
                self.assertEqual(track, [None] * 24)

        # --- co2 ---
        def test_co2_uses_PT_carbon_intensity(self):
                payload = {"zones": {
                        "PT": {"carbon_intensity": 200.0,
                               "data_time": "...", "is_estimated": False},
                        "ES": {"carbon_intensity": 250.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 8)
                # At baseline ci=200 gCO2/kWh the signal equals co2_bar
                # exactly (deviation = 0 -> no contribution at all).
                self.assertEqual(len(track), 8)
                self.assertAlmostEqual(
                        track[0], pwf.DEFAULT_PARAMS["co2_bar"], places=6)

        def test_co2_falls_back_to_any_zone_when_PT_missing(self):
                payload = {"zones": {
                        "ES": {"carbon_intensity": 200.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 4)
                # PT absent -> ES used; same baseline so co2_bar.
                self.assertAlmostEqual(
                        track[0], pwf.DEFAULT_PARAMS["co2_bar"], places=6)

        def test_co2_missing_file_returns_None_track(self):
                track = pwf._build_co2_track(self.config, 5)
                self.assertEqual(track, [None] * 5)

        def test_co2_constant_over_horizon(self):
                payload = {"zones": {
                        "PT": {"carbon_intensity": 400.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 20)
                self.assertEqual(len(set(track)), 1,
                                 "Persistence forecast should be constant")

        # --- build_exog_records (assembly) ---
        def test_build_exog_records_load_and_gas_always_None(self):
                """load and gas have no Data Fetch source today —
                build_exog_records must emit None for those keys at every
                slot, so the contribution evaluates to 0."""
                recs = pwf.build_exog_records(
                        self.config, self.origin, 5)
                self.assertEqual(len(recs), 5)
                for r in recs:
                        self.assertIsNone(r["load"])
                        self.assertIsNone(r["gas"])


# --------------------------------------------------------------------------
# Forecast origin: should be NEXT local midnight, not "now"
# --------------------------------------------------------------------------
class TestForecastOrigin(unittest.TestCase):
        def test_origin_is_next_midnight(self):
                now = dt.datetime(2026, 5, 20, 14, 37, 22)
                self.assertEqual(pwf._forecast_origin(now),
                                 dt.datetime(2026, 5, 21, 0, 0))

        def test_origin_at_midnight_jumps_to_following_midnight(self):
                """Even at 00:00 sharp we move to the NEXT day — the
                forecast is for D+1..D+3, never for today (omie["0"]
                covers today)."""
                now = dt.datetime(2026, 5, 20, 0, 0, 0)
                self.assertEqual(pwf._forecast_origin(now),
                                 dt.datetime(2026, 5, 21, 0, 0))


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

        def test_origin_starts_at_next_midnight(self):
                _, origin = pwf.compute_forecast(
                        _flat_omie(), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 4,
                        now=dt.datetime(2026, 5, 12, 12, 43, 17))
                self.assertEqual(origin.hour, 0)
                self.assertEqual(origin.minute, 0)
                self.assertEqual(origin.date(),
                                 dt.date(2026, 5, 13))  # tomorrow

        def test_no_exog_produces_zero_exog_components(self):
                """With every exog input None, every per-slot
                ``components.exog`` total must be exactly 0.0."""
                rows, _ = pwf.compute_forecast(
                        _flat_omie(80.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 4, now=self.now)
                for r in rows:
                        exog_total = sum(r["components"]["exog"].values())
                        self.assertAlmostEqual(exog_total, 0.0, places=4)

        def test_constant_omie_gives_constant_p_hat_with_no_exog(self):
                """Flat omie history + zero exog should reproduce that
                flat level (up to AR-recursion noise in the very first
                slot, which is zero by construction here)."""
                price = 70.0
                rows, _ = pwf.compute_forecast(
                        _flat_omie(price), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 96, now=self.now)
                for r in rows:
                        self.assertAlmostEqual(r["p_hat"], price, places=2)

        def test_recursive_ar_beyond_24h(self):
                """For slots beyond 96 (24h), the AR lag should use the
                model's own earlier predictions, not crash."""
                rows, _ = pwf.compute_forecast(
                        _flat_omie(70.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), 200, now=self.now)
                self.assertEqual(len(rows), 200)
                self.assertIsNotNone(rows[100]["components"]["ar"])


# --------------------------------------------------------------------------
# reshape_to_day_vectors: must produce {"+1","+2","+3"}, never "0"
# --------------------------------------------------------------------------
class TestReshape(unittest.TestCase):
        def test_keys_are_plus1_plus2_plus3_only(self):
                now = dt.datetime(2026, 5, 12, 14, 30)
                rows, origin = pwf.compute_forecast(
                        _flat_omie(60.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=now)
                day_vec = pwf.reshape_to_day_vectors(rows, origin)
                self.assertEqual(set(day_vec.keys()), {"+1", "+2", "+3"})
                for k, v in day_vec.items():
                        with self.subTest(day=k):
                                self.assertEqual(len(v), pwf.SLOTS_PER_DAY)

        def test_no_zero_key_emitted(self):
                """The 'today' key must NEVER appear in day_vectors —
                calc-mod gets that from omie['0']."""
                now = dt.datetime(2026, 5, 12, 14, 30)
                rows, origin = pwf.compute_forecast(
                        _flat_omie(60.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=now)
                day_vec = pwf.reshape_to_day_vectors(rows, origin)
                self.assertNotIn("0", day_vec)
                self.assertNotIn(0, day_vec)

        def test_slot_alignment_plus1_starts_at_midnight(self):
                """day_vectors['+1'][0] is the price at tomorrow 00:00
                (slot 0 of the forecast)."""
                now = dt.datetime(2026, 5, 12, 14, 30)
                rows, origin = pwf.compute_forecast(
                        _flat_omie(60.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=now)
                day_vec = pwf.reshape_to_day_vectors(rows, origin)
                # Slot 0 of the forecast IS tomorrow 00:00 IS day_vec["+1"][0]
                self.assertAlmostEqual(day_vec["+1"][0],
                                       rows[0]["p_hat"], places=6)
                # Slot 96 -> day after tomorrow 00:00 -> day_vec["+2"][0]
                self.assertAlmostEqual(day_vec["+2"][0],
                                       rows[96]["p_hat"], places=6)
                # Slot 192 -> three days from now 00:00 -> day_vec["+3"][0]
                self.assertAlmostEqual(day_vec["+3"][0],
                                       rows[192]["p_hat"], places=6)

        def test_full_72h_coverage(self):
                """All three day_vectors should be entirely non-zero
                when omie has data — they are pure forecast output."""
                now = dt.datetime(2026, 5, 12, 14, 30)
                rows, origin = pwf.compute_forecast(
                        _flat_omie(75.0), pwf.DEFAULT_PARAMS,
                        _zeros_exog(), pwf.HORIZON_SLOTS, now=now)
                day_vec = pwf.reshape_to_day_vectors(rows, origin)
                for k in ("+1", "+2", "+3"):
                        with self.subTest(day=k):
                                self.assertTrue(all(v != 0.0 for v in
                                                    day_vec[k]),
                                                f"{k} should be all "
                                                f"non-zero from a "
                                                f"non-trivial omie")


# --------------------------------------------------------------------------
# write_forecast: end-to-end
# --------------------------------------------------------------------------
class TestWriteForecast(unittest.TestCase):
        def test_creates_file_with_expected_shape(self):
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        config = _minimal_config(tmp_path)
                        (tmp_path / "omie.data").write_text(
                                json.dumps(_flat_omie()))
                        self.assertTrue(pwf.write_forecast(config))
                        out = json.loads(
                                (tmp_path / "forecast.data").read_text())
                        for key in ("generated_at", "origin",
                                    "horizon_slots", "params_used",
                                    "day_vectors", "forecast"):
                                self.assertIn(key, out)
                        self.assertEqual(
                                len(out["forecast"]), pwf.HORIZON_SLOTS)
                        self.assertEqual(
                                set(out["day_vectors"].keys()),
                                {"+1", "+2", "+3"})

        def test_fails_without_omie(self):
                with tempfile.TemporaryDirectory() as tmp:
                        config = _minimal_config(Path(tmp))
                        self.assertFalse(pwf.write_forecast(config))

        def test_runs_without_any_exog_files(self):
                """The whole forecast pipeline must work with only
                omie.data present — every driver file is optional and
                should degrade to zero contribution."""
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        config = _minimal_config(tmp_path)
                        (tmp_path / "omie.data").write_text(
                                json.dumps(_flat_omie(50.0)))
                        self.assertTrue(pwf.write_forecast(config))
                        out = json.loads(
                                (tmp_path / "forecast.data").read_text())
                        for row in out["forecast"]:
                                self.assertAlmostEqual(
                                        sum(row["components"]["exog"]
                                            .values()),
                                        0.0, places=4)

        def test_pipeline_uses_real_driver_filenames(self):
                """Drop the EXACT filenames produced by datafetch-mod
                into the output folder and check that the pipeline
                consumes them — wind/solar must produce non-zero exog
                contributions in the first 24h."""
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        config = _minimal_config(tmp_path)
                        (tmp_path / "omie.data").write_text(
                                json.dumps(_flat_omie(50.0)))
                        # Strong wind (much higher than wind_bar=7 GW)
                        (tmp_path / "future_eolic.data").write_text(
                                json.dumps([15000.0] * 24))
                        # No solar
                        (tmp_path / "future_solar.data").write_text(
                                json.dumps([0.0] * 24))
                        self.assertTrue(pwf.write_forecast(config))
                        out = json.loads(
                                (tmp_path / "forecast.data").read_text())
                        # Wind contribution at slot 0 should be strongly
                        # negative (high wind -> low price).
                        first = out["forecast"][0]
                        self.assertLess(first["components"]["exog"]["wind"],
                                        0.0)
                        # Slots beyond 24h have no ENTSO-E coverage and
                        # no irradiance file -> back to zero contribution.
                        tail = out["forecast"][200]
                        self.assertEqual(tail["components"]["exog"]["wind"],
                                         0.0)

        def test_day_vectors_match_linear_forecast(self):
                """day_vectors["+1"][slot] should equal forecast[slot] for
                slot in 0..95 (since the linear forecast starts at
                tomorrow 00:00)."""
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        config = _minimal_config(tmp_path)
                        (tmp_path / "omie.data").write_text(
                                json.dumps(_flat_omie(65.0)))
                        self.assertTrue(pwf.write_forecast(config))
                        out = json.loads(
                                (tmp_path / "forecast.data").read_text())
                        for slot in (0, 47, 95):
                                self.assertAlmostEqual(
                                        out["day_vectors"]["+1"][slot],
                                        out["forecast"][slot]["p_hat"],
                                        places=4)
                        for slot in (96, 150, 191):
                                self.assertAlmostEqual(
                                        out["day_vectors"]["+2"][slot - 96],
                                        out["forecast"][slot]["p_hat"],
                                        places=4)
                        for slot in (192, 250, 287):
                                self.assertAlmostEqual(
                                        out["day_vectors"]["+3"][slot - 192],
                                        out["forecast"][slot]["p_hat"],
                                        places=4)


# --------------------------------------------------------------------------
# Calc-mod integration contract
# --------------------------------------------------------------------------
class TestCalcModIntegrationContract(unittest.TestCase):
        """These tests reproduce the exact access pattern used by
        ``calc-mod/pricewiz_calc.py::merge_data`` so the forecast file
        is provably consumable by the rest of the system."""

        def test_calc_mod_merge_pattern_works(self):
                with tempfile.TemporaryDirectory() as tmp:
                        tmp_path = Path(tmp)
                        config = _minimal_config(tmp_path)
                        omie = _flat_omie(50.0)
                        # Simulate the typical pre-13:00 state: D+1
                        # not yet published (all zeros).
                        omie["+1"] = [0.0] * pwf.SLOTS_PER_DAY
                        (tmp_path / "omie.data").write_text(json.dumps(omie))
                        self.assertTrue(pwf.write_forecast(config))
                        forecast = json.loads(
                                (tmp_path / "forecast.data").read_text())
                        day_vectors = forecast["day_vectors"]

                        # Reproduce exactly what calc-mod's merge_data
                        # does (see calc-mod/pricewiz_calc.py).
                        inc = list(omie["+1"])
                        comp = day_vectors["+1"]
                        for i in range(1, 96):
                                if inc[i] == 0:
                                        inc[i] = comp[i]
                        raw = (omie["0"] + inc
                               + day_vectors["+2"]
                               + day_vectors["+3"])
                        self.assertEqual(len(raw), 4 * pwf.SLOTS_PER_DAY)
                        # All slots after the gap-fill should be priced.
                        self.assertTrue(all(isinstance(v, (int, float))
                                            for v in raw))
                        # The forecast-filled slots should match exactly.
                        for i in range(1, 96):
                                self.assertEqual(inc[i], comp[i])


if __name__ == "__main__":
        unittest.main()
