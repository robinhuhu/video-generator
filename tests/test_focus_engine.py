"""Tests for the focus follow camera engine."""
import pytest
from services.focus_engine import (
    validate_focus_points,
    compile_focus_expressions,
    get_focus_presets,
    resolve_focus_preset,
)


class TestValidateFocusPoints:
    def test_rejects_less_than_two_points(self):
        with pytest.raises(ValueError, match="至少需要 2 个"):
            validate_focus_points([{"t": 0, "x": 0.5, "y": 0.5, "zoom": 1.0}], 10.0)

    def test_rejects_empty(self):
        with pytest.raises(ValueError, match="至少需要 2 个"):
            validate_focus_points([], 10.0)

    def test_clamps_values(self):
        points = [
            {"t": -1, "x": -0.5, "y": 2.0, "zoom": 0.5},
            {"t": 100, "x": 1.5, "y": -0.1, "zoom": 10.0},
        ]
        result = validate_focus_points(points, 10.0)
        assert result[0]["t"] == 0.0
        assert result[0]["x"] == 0.0
        assert result[0]["y"] == 1.0
        assert result[0]["zoom"] == 1.0
        assert result[-1]["t"] == 10.0
        assert result[-1]["x"] == 1.0
        assert result[-1]["y"] == 0.0
        assert result[-1]["zoom"] == 4.0

    def test_sorts_by_time(self):
        points = [
            {"t": 5, "x": 0.7, "y": 0.7, "zoom": 2.0},
            {"t": 0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 10, "x": 0.3, "y": 0.3, "zoom": 1.5},
        ]
        result = validate_focus_points(points, 10.0)
        assert [p["t"] for p in result] == [0.0, 5.0, 10.0]

    def test_inserts_first_and_last_frame(self):
        points = [
            {"t": 3, "x": 0.3, "y": 0.3, "zoom": 1.8},
            {"t": 7, "x": 0.7, "y": 0.7, "zoom": 2.0},
        ]
        result = validate_focus_points(points, 12.0)
        assert result[0]["t"] == 0.0
        assert result[-1]["t"] == 12.0

    def test_no_duplicate_first_if_already_zero(self):
        points = [
            {"t": 0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 10, "x": 0.5, "y": 0.5, "zoom": 2.0},
        ]
        result = validate_focus_points(points, 10.0)
        assert result[0]["t"] == 0.0
        assert len(result) == 2


class TestCompileFocusExpressions:
    def test_returns_three_expressions(self):
        points = [
            {"t": 0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 5, "x": 0.5, "y": 0.5, "zoom": 2.0},
        ]
        result = compile_focus_expressions(points, 5.0, fps=30)
        assert "z" in result
        assert "x" in result
        assert "y" in result
        # Expressions should be quoted
        assert result["z"].startswith("'")
        assert result["z"].endswith("'")

    def test_two_point_zoom(self):
        points = [
            {"t": 0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 10, "x": 0.5, "y": 0.5, "zoom": 2.0},
        ]
        result = compile_focus_expressions(points, 10.0, fps=30)
        # z should interpolate from 1.0 to 2.0 over 300 frames
        z = result["z"]
        assert "1.0000" in z
        assert "1.0000" in z  # 1.0000 + 1.0000 * on / 300
        assert "300" in z

    def test_three_point_generates_if(self):
        points = [
            {"t": 0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 5, "x": 0.3, "y": 0.3, "zoom": 1.8},
            {"t": 10, "x": 0.5, "y": 0.5, "zoom": 1.0},
        ]
        result = compile_focus_expressions(points, 10.0, fps=30)
        z = result["z"]
        assert "if(lt(on," in z

    def test_static_zoom(self):
        points = [
            {"t": 0, "x": 0.5, "y": 0.5, "zoom": 1.5},
            {"t": 10, "x": 0.5, "y": 0.5, "zoom": 1.5},
        ]
        result = compile_focus_expressions(points, 10.0, fps=30)
        z = result["z"]
        assert "1.5000" in z

    def test_position_expressions_contain_iw_ih(self):
        points = [
            {"t": 0, "x": 0.2, "y": 0.8, "zoom": 1.0},
            {"t": 5, "x": 0.8, "y": 0.2, "zoom": 2.0},
        ]
        result = compile_focus_expressions(points, 5.0, fps=30)
        assert "iw" in result["x"]
        assert "ih" in result["y"]
        assert "zoom" in result["x"]
        assert "zoom" in result["y"]


class TestFocusPresets:
    def test_presets_exist(self):
        presets = get_focus_presets()
        assert len(presets) >= 3
        for name, points in presets.items():
            assert len(points) >= 2
            assert points[0]["t"] == 0.0

    def test_resolve_preset_scales_time(self):
        points = resolve_focus_preset("scan_left_to_right", 10.0)
        assert len(points) >= 2
        assert points[0]["t"] == 0.0
        assert points[-1]["t"] == 10.0

    def test_resolve_unknown_preset_returns_empty(self):
        assert resolve_focus_preset("nonexistent", 5.0) == []

    def test_all_presets_compile(self):
        """Ensure every built-in preset compiles without error."""
        for name in get_focus_presets():
            points = resolve_focus_preset(name, 8.0)
            result = compile_focus_expressions(points, 8.0, fps=30)
            assert "z" in result and "x" in result and "y" in result
