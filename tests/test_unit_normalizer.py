"""
tests/test_unit_normalizer.py
==============================
Unit tests for the epsilon clamping introduced in UnitNormalizer.

Verifies that:
  - Values with |value| < EPSILON are clamped to 0.0
  - Values with |value| >= EPSILON are left unchanged
  - The clamp applies to both positive and negative near-zero artifacts
  - The actual artifact value that triggered the fix is corrected
  - Custom epsilon values are respected
"""

import polars as pl
import pytest

from analytics.cleaning.unit_normalizer import EPSILON, _clamp_expr


# ---------------------------------------------------------------------------
# _clamp_expr — the four required cases
# ---------------------------------------------------------------------------

class TestClampExpr:
    """Tests for the _clamp_expr Polars expression helper."""

    def _apply(self, values: list[float | None], epsilon: float = EPSILON) -> list:
        df = pl.DataFrame({"v": values}, schema={"v": pl.Float64})
        return df.with_columns(_clamp_expr(pl.col("v"), epsilon).alias("out"))["out"].to_list()

    def test_small_positive_clamped_to_zero(self):
        """0.0000002 (2e-7) is below EPSILON (1e-6) → clamped to 0.0"""
        result = self._apply([2e-7])
        assert result[0] == 0.0

    def test_small_negative_clamped_to_zero(self):
        """-0.0000003 (-3e-7) has |value| < EPSILON → clamped to 0.0"""
        result = self._apply([-3e-7])
        assert result[0] == 0.0

    def test_large_positive_unchanged(self):
        """0.001 (1e-3) is above EPSILON → unchanged"""
        result = self._apply([0.001])
        assert result[0] == pytest.approx(0.001)

    def test_large_negative_unchanged(self):
        """-0.01 (-1e-2) has |value| > EPSILON → unchanged"""
        result = self._apply([-0.01])
        assert result[0] == pytest.approx(-0.01)

    # -----------------------------------------------------------------------
    # Additional correctness cases
    # -----------------------------------------------------------------------

    def test_exact_epsilon_boundary_not_clamped(self):
        """Value equal to EPSILON is NOT clamped (condition is strictly < epsilon)."""
        result = self._apply([EPSILON])
        assert result[0] == pytest.approx(EPSILON)

    def test_just_below_epsilon_clamped(self):
        """Value just below EPSILON is clamped."""
        just_below = EPSILON * 0.9999
        result = self._apply([just_below])
        assert result[0] == 0.0

    def test_zero_input_stays_zero(self):
        """Exact zero is handled without error and stays zero."""
        result = self._apply([0.0])
        assert result[0] == 0.0

    def test_null_propagates(self):
        """Null input must remain null after clamping."""
        result = self._apply([None])
        assert result[0] is None

    def test_mixed_values(self):
        """Only near-zero values are clamped; others pass through."""
        values = [2e-7, -3e-7, 0.001, -0.01, 100.0, None]
        result = self._apply(values)
        assert result[0] == 0.0              # 2e-7 clamped
        assert result[1] == 0.0              # -3e-7 clamped
        assert result[2] == pytest.approx(0.001)
        assert result[3] == pytest.approx(-0.01)
        assert result[4] == pytest.approx(100.0)
        assert result[5] is None

    def test_custom_epsilon(self):
        """A custom epsilon threshold is respected."""
        custom_eps = 0.005
        result = self._apply([0.003], epsilon=custom_eps)  # 0.003 < 0.005 → 0
        assert result[0] == 0.0
        result2 = self._apply([0.006], epsilon=custom_eps)  # 0.006 > 0.005 → unchanged
        assert result2[0] == pytest.approx(0.006)

    def test_actual_artifact_value_clamped(self):
        """The specific artifact value discovered in INDIA POST PAYMENTS BANK May 2022."""
        artifact = -2.999999560415745e-07
        result = self._apply([artifact])
        assert result[0] == 0.0, (
            f"Expected 0.0 for artifact value {artifact!r}, got {result[0]!r}"
        )

    def test_large_values_not_affected(self):
        """Large financial values are never touched."""
        large_values = [1.0, 1000.0, 99999.0, -50.5]
        result = self._apply(large_values)
        for original, clamped in zip(large_values, result):
            assert clamped == pytest.approx(original), (
                f"Value {original} was unexpectedly modified to {clamped}"
            )
