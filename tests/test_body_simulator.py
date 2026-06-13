"""Unit tests for the pure body-simulator helpers."""

from ai_backend.utils.body_simulator import (
    default_recovery_rates,
    has_organ_keys,
)


def test_default_recovery_rates_applies_metric_heuristics():
    body_state = {
        "Brain": {"cortisol": 25.0, "serotonin": 120.0, "focusLevel": 80.0},
        "Heart": {"bloodSugar": 95.0},
        "Liver": {"alcoholLoad": 0.4},
        "Kidneys": {"hydration": 80.0},
        "Intestines": {"inflammation": 3.0},
    }

    rates = default_recovery_rates(body_state)

    assert rates["Brain"]["cortisol"] == -1.5
    assert rates["Brain"]["serotonin"] == 0.5
    # An unmatched metric falls back to no drift.
    assert rates["Brain"]["focusLevel"] == 0.0
    assert rates["Heart"]["bloodSugar"] == -2.0
    assert rates["Liver"]["alcoholLoad"] == -2.0
    assert rates["Kidneys"]["hydration"] == -1.0
    assert rates["Intestines"]["inflammation"] == -0.3


def test_default_recovery_rates_is_case_insensitive():
    rates = default_recovery_rates({"Brain": {"StressLevel": 40, "blood_sugar": 90}})
    assert rates["Brain"]["StressLevel"] == -1.5
    assert rates["Brain"]["blood_sugar"] == -2.0


def test_default_recovery_rates_skips_non_dict_values():
    rates = default_recovery_rates({"Brain": {"cortisol": 10}, "meta": "not-a-dict"})
    assert "meta" not in rates
    assert rates["Brain"]["cortisol"] == -1.5


def test_default_recovery_rates_preserves_structure_shape():
    body_state = {"Heart": {"HRV": 70.0, "heartRate": 65.0}}
    rates = default_recovery_rates(body_state)
    assert set(rates) == set(body_state)
    assert set(rates["Heart"]) == set(body_state["Heart"])


def test_has_organ_keys():
    assert has_organ_keys({"Brain": {}, "Heart": {}}) is True
    assert has_organ_keys({"baseline_state": {}, "recovery_rates": {}}) is False
    assert has_organ_keys({}) is False
