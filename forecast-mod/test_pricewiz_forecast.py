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

        def test_rejects_negative_co2_beta(self):
                """beta_co2 is sign-locked >= 0: a dirtier grid never
                lowers the price tilt."""
                bad = dict(pwf.DEFAULT_PARAMS, beta_co2=-1.0)
                with self.assertRaises(AssertionError):
                        pwf.validate_params(bad)

        def test_rejects_non_positive_co2_span(self):
                for bad_span in (0.0, -10.0):
                        with self.subTest(co2_span=bad_span):
                                bad = dict(pwf.DEFAULT_PARAMS,
                                           co2_span=bad_span)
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
                # Each deviation driver at its X_bar -> zero; the centred
                # co2 driver at tilt 0 -> zero.
                row = {"wind": p["wind_bar"], "solar": p["solar_bar"],
                       "load": p["load_bar"], "gas": p["gas_bar"],
                       "co2": 0.0}
                total, _ = pwf._exog_contribution(row, p)
                self.assertEqual(total, 0.0)

        def test_extra_wind_lowers_price(self):
                p = pwf.DEFAULT_PARAMS
                row = {"wind": p["wind_bar"] + 1,
                       "solar": p["solar_bar"], "load": p["load_bar"],
                       "gas": p["gas_bar"], "co2": 0.0}
                total, _ = pwf._exog_contribution(row, p)
                self.assertLess(total, 0)

        def test_extra_gas_raises_price(self):
                p = pwf.DEFAULT_PARAMS
                row = {"wind": p["wind_bar"], "solar": p["solar_bar"],
                       "load": p["load_bar"], "gas": p["gas_bar"] + 1,
                       "co2": 0.0}
                total, _ = pwf._exog_contribution(row, p)
                self.assertGreater(total, 0)

        def test_positive_co2_tilt_raises_price(self):
                """A dirty-grid tilt (positive co2 value) pushes price
                UP — co2 is the centred driver, no X_bar subtraction."""
                p = pwf.DEFAULT_PARAMS
                row = {"co2": 0.8}      # strongly dirty tilt
                total, breakdown = pwf._exog_contribution(row, p)
                self.assertGreater(breakdown["co2"], 0.0)
                self.assertAlmostEqual(
                        breakdown["co2"], p["beta_co2"] * 0.8, places=6)

        def test_negative_co2_tilt_lowers_price(self):
                """A clean-grid tilt (negative co2 value) pushes price
                DOWN."""
                p = pwf.DEFAULT_PARAMS
                row = {"co2": -0.6}     # strongly clean tilt
                total, breakdown = pwf._exog_contribution(row, p)
                self.assertLess(breakdown["co2"], 0.0)

        def test_co2_zero_tilt_contributes_nothing(self):
                """An average grid mix (tilt 0) or a missing co2 reading
                contributes exactly nothing."""
                p = pwf.DEFAULT_PARAMS
                _, b_none = pwf._exog_contribution({"co2": None}, p)
                self.assertEqual(b_none["co2"], 0.0)
                _, b_zero = pwf._exog_contribution({"co2": 0.0}, p)
                self.assertEqual(b_zero["co2"], 0.0)

        def test_co2_tilt_contribution_is_bounded_by_beta(self):
                """The co2 tilt lives in (-1, 1), so its price
                contribution can never exceed beta_co2 in magnitude."""
                p = pwf.DEFAULT_PARAMS
                for tilt in (-0.99, -0.5, 0.3, 0.99):
                        _, b = pwf._exog_contribution({"co2": tilt}, p)
                        self.assertLessEqual(abs(b["co2"]),
                                             p["beta_co2"])

        def test_missing_key_contributes_zero(self):
                """An exog key absent from the record should contribute
                0 — never raise."""
                row = {"wind": 10.0}  # only wind; rest of the keys missing
                total, breakdown = pwf._exog_contribution(
                        row, pwf.DEFAULT_PARAMS)
                self.assertEqual(breakdown["solar"], 0.0)
                self.assertEqual(breakdown["load"], 0.0)
                self.assertEqual(breakdown["co2"], 0.0)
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

        # --- solar robustness: interior-gap interpolation ---
        def test_ghi_interior_gap_is_interpolated(self):
                """An isolated null GHI sample between two real readings
                must be linearly interpolated, not left as None."""
                track = [100.0, None, None, 400.0]
                filled = pwf._interpolate_interior_gaps(track, max_gap=8)
                self.assertEqual(filled[0], 100.0)
                self.assertAlmostEqual(filled[1], 200.0, places=6)
                self.assertAlmostEqual(filled[2], 300.0, places=6)
                self.assertEqual(filled[3], 400.0)

        def test_ghi_leading_trailing_gaps_left_alone(self):
                """Leading/trailing None runs cannot be bracketed and
                must be preserved (we never extrapolate)."""
                track = [None, 100.0, 200.0, None]
                filled = pwf._interpolate_interior_gaps(track)
                self.assertIsNone(filled[0])
                self.assertIsNone(filled[3])

        def test_ghi_long_gap_not_filled(self):
                """A gap longer than max_gap is left as None — we do not
                fabricate a whole missing afternoon."""
                track = [10.0] + [None] * 20 + [10.0]
                filled = pwf._interpolate_interior_gaps(track, max_gap=8)
                self.assertTrue(all(v is None for v in filled[1:21]))

        def test_solar_track_repairs_dropped_midday_sample(self):
                """End-to-end: a single dropped GHI sample at midday is
                interpolated so the solar driver has no false zero."""
                # ENTSO-E covers 24h at 5 GW.
                (self.path / "future_solar.data").write_text(
                        json.dumps([5000.0] * 24))
                today = dt.date.today()
                origin_offset = (self.origin.date() - today).days
                # Build a bright day, then punch ONE null at slot 48.
                ghi = [500.0] * 96
                ghi[48] = None
                days = {}
                for k in (origin_offset, origin_offset + 1,
                          origin_offset + 2):
                        key = (f"+{k}" if k > 0 else "0" if k == 0
                               else f"{k}")
                        days[key] = {"ghi": list(ghi),
                                     "dni": [None] * 96,
                                     "air_temp": [None] * 96}
                (self.path / "irradiance.data").write_text(
                        json.dumps({"days": days}))
                track = pwf._build_solar_track(
                        self.config, self.origin, 288)
                # Slot 48 of D+2 (index 96 + 48 = 144) is outside the
                # ENTSO-E window and had a null GHI — it must have been
                # repaired, so it is non-zero (not a false midday zero).
                self.assertIsNotNone(track[144])
                self.assertGreater(track[144], 0.0)

        # --- solar robustness: dawn/dusk non-linearity ---
        def test_daylight_weight_ramp(self):
                """_daylight_weight is 0 below GHI_DARK, 1 above
                GHI_BRIGHT, and monotone in between."""
                self.assertEqual(pwf._daylight_weight(0.0), 0.0)
                self.assertEqual(
                        pwf._daylight_weight(pwf.GHI_DARK), 0.0)
                self.assertEqual(
                        pwf._daylight_weight(pwf.GHI_BRIGHT), 1.0)
                self.assertEqual(pwf._daylight_weight(10000.0), 1.0)
                mid = (pwf.GHI_DARK + pwf.GHI_BRIGHT) / 2.0
                w_mid = pwf._daylight_weight(mid)
                self.assertGreater(w_mid, 0.0)
                self.assertLess(w_mid, 1.0)
                # Monotone
                lo = pwf._daylight_weight(mid - 20)
                hi = pwf._daylight_weight(mid + 20)
                self.assertLess(lo, w_mid)
                self.assertLess(w_mid, hi)

        def test_solar_dawn_is_suppressed_vs_linear(self):
                """At a dim dawn slot the projected generation must be
                LOWER than a naive linear (k*G) projection — the
                daylight weight bends the curve down at low light."""
                # ENTSO-E: a bright midday block we can fit k on, and
                # nothing for the dawn slots we want to test.
                solar = [0.0] * 24
                for h in range(10, 15):       # 10:00-15:00 bright
                        solar[h] = 6000.0
                (self.path / "future_solar.data").write_text(
                        json.dumps(solar))
                today = dt.date.today()
                origin_offset = (self.origin.date() - today).days
                # GHI: bright at midday (matches ENTSO-E), dim at dawn.
                ghi = [0.0] * 96
                for slot in range(40, 60):    # midday bright
                        ghi[slot] = 600.0
                ghi[28] = 60.0                # a dim dawn slot (07:00)
                days = {}
                for k in (origin_offset, origin_offset + 1,
                          origin_offset + 2):
                        key = (f"+{k}" if k > 0 else "0" if k == 0
                               else f"{k}")
                        days[key] = {"ghi": list(ghi),
                                     "dni": [None] * 96,
                                     "air_temp": [None] * 96}
                (self.path / "irradiance.data").write_text(
                        json.dumps({"days": days}))
                track = pwf._build_solar_track(
                        self.config, self.origin, 288)
                # k fitted on bright midday slots ~ 6 GW / 600 = 0.01.
                # Dawn slot 28 of D+2 -> index 96 + 28 = 124, GHI 60.
                naive = 0.01 * 60.0
                self.assertIsNotNone(track[124])
                # The weighted projection must be strictly below naive.
                self.assertLess(track[124], naive)
                self.assertGreaterEqual(track[124], 0.0)

        # --- solar robustness: climatology fallback ---
        def test_solar_climatology_fills_tail_without_irradiance(self):
                """With NO irradiance.data, the post-24h tail must still
                be filled — from the ENTSO-E daily-shape climatology —
                instead of collapsing to None."""
                # A clear diurnal shape over 24h: zero at night, a bell
                # around midday.
                solar = []
                for h in range(24):
                        bell = max(0.0, 1.0 - abs(h - 12) / 6.0) * 8000.0
                        solar.append(bell)
                (self.path / "future_solar.data").write_text(
                        json.dumps(solar))
                # No irradiance.data on disk.
                track = pwf._build_solar_track(
                        self.config, self.origin, 288)
                # First 24h from ENTSO-E.
                self.assertIsNotNone(track[48])     # midday D+1
                # Tail (D+2, D+3) filled by climatology -> midday slots
                # non-zero, night slots ~zero.
                self.assertIsNotNone(track[96 + 48])    # midday D+2
                self.assertGreater(track[96 + 48], 0.0)
                self.assertIsNotNone(track[192 + 48])   # midday D+3
                self.assertGreater(track[192 + 48], 0.0)
                # Climatology preserves the shape: midday > midnight.
                self.assertGreater(track[192 + 48], track[192 + 0])

        def test_solar_climatology_repeats_daily_shape(self):
                """The climatology tail should reproduce the average
                same-slot ENTSO-E value — D+2 midday ~ D+1 midday."""
                solar = []
                for h in range(24):
                        bell = max(0.0, 1.0 - abs(h - 12) / 6.0) * 8000.0
                        solar.append(bell)
                (self.path / "future_solar.data").write_text(
                        json.dumps(solar))
                track = pwf._build_solar_track(
                        self.config, self.origin, 288)
                # Slot 48 (12:00) D+1 vs D+2 vs D+3 should match: the
                # ENTSO-E block is one day, so the climatology of that
                # one day repeats verbatim.
                self.assertAlmostEqual(track[48], track[96 + 48],
                                       places=4)
                self.assertAlmostEqual(track[48], track[192 + 48],
                                       places=4)

        # --- co2 driver: carbon-intensity non-linear tilt ---
        def test_co2_uses_PT_carbon_intensity(self):
                payload = {"zones": {
                        "PT": {"carbon_intensity": 200.0,
                               "data_time": "...", "is_estimated": False},
                        "ES": {"carbon_intensity": 250.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 8)
                self.assertEqual(len(track), 8)
                # carbon_intensity == co2_bar (200) -> tilt exactly 0.
                self.assertAlmostEqual(track[0], 0.0, places=9)

        def test_co2_dirty_grid_gives_positive_tilt(self):
                """carbon_intensity well above co2_bar -> positive tilt
                (dirty grid => CCGT likely on margin => price up)."""
                payload = {"zones": {
                        "PT": {"carbon_intensity": 380.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 4)
                self.assertGreater(track[0], 0.0)
                # Tilt is bounded in (-1, 1).
                self.assertLess(track[0], 1.0)

        def test_co2_clean_grid_gives_negative_tilt(self):
                """carbon_intensity well below co2_bar -> negative
                tilt."""
                payload = {"zones": {
                        "PT": {"carbon_intensity": 60.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 4)
                self.assertLess(track[0], 0.0)
                self.assertGreater(track[0], -1.0)

        def test_co2_tilt_is_bounded_and_saturates(self):
                """Even an absurdly dirty grid cannot push the tilt past
                the (-1, 1) bound — saturation by construction."""
                payload = {"zones": {
                        "PT": {"carbon_intensity": 5000.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 2)
                self.assertLess(track[0], 1.0)
                self.assertGreater(track[0], 0.9)  # near, not past, 1

        def test_co2_tilt_symmetric_around_reference(self):
                """A reading co2_span above co2_bar and one co2_span
                below should give equal-and-opposite tilts."""
                p = pwf.DEFAULT_PARAMS
                hi = p["co2_bar"] + p["co2_span"]
                lo = p["co2_bar"] - p["co2_span"]
                for ci, sign in ((hi, +1), (lo, -1)):
                        payload = {"zones": {"PT": {
                                "carbon_intensity": ci}}}
                        (self.path / "co2.data").write_text(
                                json.dumps(payload))
                        t = pwf._build_co2_track(self.config, 1)[0]
                        # x = +/-1 -> tilt = +/- 1/sqrt(2)
                        self.assertAlmostEqual(
                                t, sign * (1.0 / (2.0 ** 0.5)), places=6)

        def test_co2_monotone_in_intensity(self):
                """Higher carbon_intensity must never yield a lower
                tilt."""
                tilts = []
                for ci in (50.0, 150.0, 250.0, 400.0):
                        payload = {"zones": {"PT": {
                                "carbon_intensity": ci}}}
                        (self.path / "co2.data").write_text(
                                json.dumps(payload))
                        tilts.append(
                                pwf._build_co2_track(self.config, 1)[0])
                self.assertEqual(tilts, sorted(tilts))

        def test_co2_falls_back_to_any_zone_when_PT_missing(self):
                payload = {"zones": {
                        "ES": {"carbon_intensity": 200.0,
                               "data_time": "...", "is_estimated": False},
                }}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 4)
                self.assertAlmostEqual(track[0], 0.0, places=9)

        def test_co2_missing_file_returns_None_track(self):
                track = pwf._build_co2_track(self.config, 5)
                self.assertEqual(track, [None] * 5)

        def test_co2_negative_intensity_rejected(self):
                """A nonsensical negative carbon_intensity -> None
                track, never a crash."""
                payload = {"zones": {
                        "PT": {"carbon_intensity": -10.0}}}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 3)
                self.assertEqual(track, [None] * 3)

        def test_co2_constant_over_horizon(self):
                """co2.data is a snapshot — the tilt is held constant
                (persistence) across the whole horizon."""
                payload = {"zones": {
                        "PT": {"carbon_intensity": 320.0}}}
                (self.path / "co2.data").write_text(json.dumps(payload))
                track = pwf._build_co2_track(self.config, 20)
                self.assertEqual(len(set(track)), 1)

        # --- the _co2_tilt mapping itself ---
        def test_co2_tilt_zero_at_reference(self):
                p = pwf.DEFAULT_PARAMS
                self.assertEqual(
                        pwf._co2_tilt(p["co2_bar"], p["co2_bar"],
                                      p["co2_span"]),
                        0.0)

        def test_co2_tilt_bounded_in_open_unit_interval(self):
                p = pwf.DEFAULT_PARAMS
                for ci in (0.0, 50.0, 200.0, 1000.0, 1e6):
                        t = pwf._co2_tilt(ci, p["co2_bar"],
                                          p["co2_span"])
                        self.assertGreater(t, -1.0)
                        self.assertLess(t, 1.0)

        # --- build_exog_records (assembly) ---
        def test_build_exog_records_load_and_gas_always_None(self):
                """load and gas have no Data Fetch source today —
                build_exog_records emits None for those keys at every
                slot.  co2 IS fed (the carbon-intensity tilt)."""
                payload = {"zones": {
                        "PT": {"carbon_intensity": 320.0}}}
                (self.path / "co2.data").write_text(json.dumps(payload))
                recs = pwf.build_exog_records(
                        self.config, self.origin, 5)
                self.assertEqual(len(recs), 5)
                for r in recs:
                        self.assertIsNone(r["load"])
                        self.assertIsNone(r["gas"])
                        # co2 IS populated from co2.data (a tilt value).
                        self.assertIsNotNone(r["co2"])

        def test_build_exog_records_co2_none_without_file(self):
                """With no co2.data on disk the co2 key degrades to
                None (zero contribution)."""
                recs = pwf.build_exog_records(
                        self.config, self.origin, 3)
                for r in recs:
                        self.assertIsNone(r["co2"])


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
