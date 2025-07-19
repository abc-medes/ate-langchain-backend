"""
Utility to compute an overall 0-100 health score plus per-organ scores
from a full BodySystemModel snapshot.

Example
-------
from ai_backend.utils import calculate_overall_health_score
overall, organ_scores = calculate_overall_health_score(body_state_dict)
"""

from __future__ import annotations
from typing import Dict, Tuple

# ---------------------------------------------------------------------
# Weights – relative importance of each organ and its metrics
# ---------------------------------------------------------------------
_WEIGHTS: Dict[str, Dict] = {
    "Brain":   {"weight": 0.15, "metrics": {"cortisol": 0.3, "serotonin": 0.3, "sleepRhythm": 0.2, "stressLevel": 0.2}},
    "Heart":   {"weight": 0.15, "metrics": {"HRV": 0.3, "heartRate": 0.2, "bloodSugar": 0.25, "bloodPressure": 0.25}},
    "Liver":   {"weight": 0.10, "metrics": {"alcoholLoad": 0.3, "liverEnzymes": 0.3, "detoxCapacity": 0.2, "fatProcessing": 0.2}},
    "Lungs":   {"weight": 0.10, "metrics": {"lungHealth": 0.4, "pmExposure": 0.3, "respiratoryRate": 0.15, "oxygenSaturation": 0.15}},
    "Kidneys": {"weight": 0.10, "metrics": {"hydration": 0.3, "toxicityLoad": 0.3, "ureaClearance": 0.2, "electrolyteBalance": 0.2}},
    "Nervous": {"weight": 0.10, "metrics": {"focusLevel": 0.25, "anxietyLevel": 0.25, "moodStability": 0.25, "neuroFlexibility": 0.25}},
    "Stomach": {"weight": 0.05, "metrics": {"acidity": 0.3, "nauseaRisk": 0.3, "foodRetention": 0.2, "digestionSpeed": 0.2}},
    "Endocrine": {
        "weight": 0.15,
        "metrics": {"thyroidFunction": 0.3, "insulinSensitivity": 0.4, "estrogenTestosteroneRatio": 0.3},
    },
    "Intestines": {
        "weight": 0.10,
        "metrics": {"gasLevel": 0.2, "inflammation": 0.4, "absorptionRate": 0.2, "gutBacteriaDiversity": 0.2},
    },
}

# ---------------------------------------------------------------------
# Normalisation ranges – healthy min / max for each metric
# invert=True  → lower value means better score
# ---------------------------------------------------------------------
_NORMAL_RANGES: Dict[str, Dict] = {
    # Brain
    "cortisol": {"min": 10, "max": 20, "invert": True},
    "serotonin": {"min": 50, "max": 200, "invert": False},
    "sleepRhythm": {"min": 80, "max": 100, "invert": False},
    "stressLevel": {"min": 0, "max": 40, "invert": True},
    # Heart
    "HRV": {"min": 50, "max": 100, "invert": False},
    "heartRate": {"min": 60, "max": 100, "invert": True},
    "bloodSugar": {"min": 70, "max": 100, "invert": True},
    "bloodPressure": {"min": 90, "max": 120, "invert": True},
    # Liver
    "alcoholLoad": {"min": 0, "max": 1, "invert": True},
    "liverEnzymes": {"min": 7, "max": 40, "invert": True},
    "detoxCapacity": {"min": 80, "max": 100, "invert": False},
    "fatProcessing": {"min": 70, "max": 100, "invert": False},
    # Lungs
    "lungHealth": {"min": 90, "max": 100, "invert": False},
    "pmExposure": {"min": 0, "max": 12, "invert": True},
    "respiratoryRate": {"min": 12, "max": 20, "invert": True},
    "oxygenSaturation": {"min": 95, "max": 100, "invert": False},
    # Kidneys
    "hydration": {"min": 75, "max": 100, "invert": False},
    "toxicityLoad": {"min": 0, "max": 10, "invert": True},
    "ureaClearance": {"min": 60, "max": 125, "invert": False},
    "electrolyteBalance": {"min": 85, "max": 100, "invert": False},
    # Nervous
    "focusLevel": {"min": 70, "max": 100, "invert": False},
    "anxietyLevel": {"min": 0, "max": 20, "invert": True},
    "moodStability": {"min": 70, "max": 100, "invert": False},
    "neuroFlexibility": {"min": 70, "max": 100, "invert": False},
    # Stomach
    "acidity": {"min": 1.5, "max": 3.5, "invert": True},
    "nauseaRisk": {"min": 0, "max": 10, "invert": True},
    "foodRetention": {"min": 1, "max": 2, "invert": True},
    "digestionSpeed": {"min": 50, "max": 100, "invert": False},
    # Endocrine
    "thyroidFunction": {"min": 40, "max": 100, "invert": False},
    "insulinSensitivity": {"min": 75, "max": 100, "invert": False},
    "estrogenTestosteroneRatio": {"min": 0.8, "max": 1.2, "invert": True},
    # Intestines
    "gasLevel": {"min": 0, "max": 5, "invert": True},
    "inflammation": {"min": 0, "max": 10, "invert": True},
    "absorptionRate": {"min": 80, "max": 100, "invert": False},
    "gutBacteriaDiversity": {"min": 70, "max": 100, "invert": False},
}


def _normalize(value: float, v_min: float, v_max: float, invert: bool = False) -> float:
    """Clamp and scale to 0-100.  If invert=True, lower value → higher score."""
    value = max(v_min, min(v_max, value))
    pct = (value - v_min) / (v_max - v_min) * 100
    return 100 - pct if invert else pct


# ---------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------
def calculate_overall_health_score(body_state: Dict[str, Dict[str, float]]) -> Tuple[float, Dict[str, float]]:
    """
    Parameters
    ----------
    body_state : dict
        Full BodySystemModel snapshot:
        { "Brain": { "cortisol": 25.0, ... }, "Heart": { ... }, ... }

    Returns
    -------
    overall_score : float  – weighted composite (0-100)
    organ_scores  : dict   – per-organ scores, rounded to 2 decimals
    """
    organ_scores: Dict[str, float] = {}
    overall_score = 0.0

    for organ, metrics in body_state.items():
        if organ not in _WEIGHTS:
            continue

        o_weight = _WEIGHTS[organ]["weight"]
        m_weights = _WEIGHTS[organ]["metrics"]
        o_score = 0.0

        for metric, value in metrics.items():
            if metric not in m_weights:
                continue
            cfg = _NORMAL_RANGES.get(metric, {"min": 0, "max": 100, "invert": False})
            norm_val = _normalize(value, cfg["min"], cfg["max"], cfg["invert"])
            o_score += norm_val * m_weights[metric]

        organ_scores[organ] = round(o_score, 2)
        overall_score += o_score * o_weight

    wraped_json = {
        "overall_score": round(overall_score),
        "organ_scores": organ_scores
    }

    return wraped_json
