"""Unit tests for the health-score calculator."""


from ai_backend.utils.health_score import (
    _normalize,
    calculate_overall_health_score,
)


def _healthy_body_state():
    """A full body state where every metric sits at its healthy optimum.

    All nine organs are present so their weights sum to 1.0 and a perfect state
    yields an overall score near 100.
    """
    return {
        "Brain": {"cortisol": 10, "serotonin": 200, "sleepRhythm": 100, "stressLevel": 0},
        "Heart": {"HRV": 100, "heartRate": 60, "bloodSugar": 70, "bloodPressure": 90},
        "Liver": {"alcoholLoad": 0, "liverEnzymes": 7, "detoxCapacity": 100, "fatProcessing": 100},
        "Lungs": {"lungHealth": 100, "pmExposure": 0, "respiratoryRate": 12, "oxygenSaturation": 100},
        "Kidneys": {"hydration": 100, "toxicityLoad": 0, "ureaClearance": 125, "electrolyteBalance": 100},
        "Nervous": {"focusLevel": 100, "anxietyLevel": 0, "moodStability": 100, "neuroFlexibility": 100},
        "Stomach": {"acidity": 1.5, "nauseaRisk": 0, "foodRetention": 1, "digestionSpeed": 100},
        "Endocrine": {"thyroidFunction": 100, "insulinSensitivity": 100, "estrogenTestosteroneRatio": 0.8},
        "Intestines": {"gasLevel": 0, "inflammation": 0, "absorptionRate": 100, "gutBacteriaDiversity": 100},
    }


def _poor_body_state():
    return {
        "Brain": {"cortisol": 20, "serotonin": 50, "sleepRhythm": 80, "stressLevel": 40},
        "Heart": {"HRV": 50, "heartRate": 100, "bloodSugar": 100, "bloodPressure": 120},
    }


def test_normalize_clamps_and_scales():
    assert _normalize(50, 0, 100) == 50
    assert _normalize(-10, 0, 100) == 0  # clamped low
    assert _normalize(200, 0, 100) == 100  # clamped high


def test_normalize_inverts_when_lower_is_better():
    # At the healthy minimum an inverted metric scores 100.
    assert _normalize(0, 0, 40, invert=True) == 100
    assert _normalize(40, 0, 40, invert=True) == 0


def test_overall_score_is_high_for_healthy_state():
    result = calculate_overall_health_score(_healthy_body_state())
    assert 0 <= result["overall_score"] <= 100
    assert result["overall_score"] >= 85
    # Healthy organs should surface as strengths, not concerns.
    assert result["strengths"]
    assert result["concerns"] == []


def test_overall_score_is_lower_for_poor_state():
    healthy = calculate_overall_health_score(_healthy_body_state())["overall_score"]
    poor = calculate_overall_health_score(_poor_body_state())["overall_score"]
    assert poor < healthy


def test_unknown_organs_are_ignored():
    result = calculate_overall_health_score({"Spleen": {"foo": 10}})
    assert result["organ_scores"] == {}
    assert result["overall_score"] == 0


def test_organ_scores_are_bounded():
    result = calculate_overall_health_score(_healthy_body_state())
    for score in result["organ_scores"].values():
        assert 0 <= score <= 100


def test_result_contains_expected_keys():
    result = calculate_overall_health_score(_healthy_body_state())
    assert set(result) >= {
        "overall_score",
        "organ_scores",
        "strengths",
        "concerns",
        "all_analyses",
        "diagnosis_text",
    }
    assert isinstance(result["diagnosis_text"], str)


def test_empty_state_is_balanced():
    result = calculate_overall_health_score({})
    assert result["overall_score"] == 0
    assert result["diagnosis_text"] == "Overall health is balanced."
