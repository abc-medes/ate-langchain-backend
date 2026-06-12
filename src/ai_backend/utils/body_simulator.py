"""Pure helpers for the body-simulator domain.

These functions contain no I/O or LLM calls so they can be unit-tested in
isolation and reused across services.
"""

from __future__ import annotations

from typing import Any, Dict

# Per-hour drift applied to a metric when no explicit recovery rate is supplied.
# Negative values decay a metric back toward baseline; positive values build it
# up. Keys are matched case-insensitively as substrings of the metric name.
_DEFAULT_RECOVERY_RULES: tuple[tuple[tuple[str, ...], float], ...] = (
    (("stress", "cortisol"), -1.5),
    (("serotonin", "mood"), 0.5),
    (("bloodsugar", "blood_sugar"), -2.0),
    (("alcohol",), -2.0),
    (("hydration",), -1.0),
    (("inflammation",), -0.3),
)

# Canonical set of organs the simulator models.
ORGAN_KEYS = frozenset(
    {
        "Brain",
        "Heart",
        "Lungs",
        "Liver",
        "Stomach",
        "Intestines",
        "Kidneys",
        "Endocrine",
        "Nervous",
    }
)


def _recovery_rate_for(metric_name: str) -> float:
    """Return the default per-hour recovery rate for a single metric."""
    lowered = metric_name.lower()
    for keywords, rate in _DEFAULT_RECOVERY_RULES:
        if any(keyword in lowered for keyword in keywords):
            return rate
    return 0.0


def default_recovery_rates(
    body_state: Dict[str, Dict[str, Any]],
) -> Dict[str, Dict[str, float]]:
    """Derive sensible default recovery rates from a baseline body state.

    Used as a fallback when the LLM returns a raw organ-level body state without
    the accompanying ``recovery_rates`` map. Each metric is assigned a per-hour
    drift based on simple, well-known heuristics (e.g. cortisol decays, serotonin
    recovers).

    Parameters
    ----------
    body_state:
        Mapping of organ name -> { metric name -> value }.

    Returns
    -------
    Mapping of organ name -> { metric name -> per-hour recovery rate }.
    Organs whose value is not a dict are skipped.
    """
    rates: Dict[str, Dict[str, float]] = {}
    for organ_name, metrics in body_state.items():
        if not isinstance(metrics, dict):
            continue
        rates[organ_name] = {
            metric_name: _recovery_rate_for(metric_name) for metric_name in metrics
        }
    return rates


def has_organ_keys(payload: Dict[str, Any]) -> bool:
    """True if ``payload`` looks like a raw organ-level body state."""
    return any(key in payload for key in ORGAN_KEYS)
