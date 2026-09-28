"""Shared threshold evaluation helpers."""

from typing import Any, Callable, Optional


DEFAULT_ZERO_GUARD_ABS = 1.0


def _is_missing_value(value: Any) -> bool:
    if value is None:
        return True

    if isinstance(value, str) and value.strip() == "":
        return True

    try:
        return bool(value != value)
    except Exception:
        return False


def get_zero_guard_abs(rule: Optional[dict]) -> Optional[float]:
    if not isinstance(rule, dict):
        return None

    if 'zeroGuardAbs' not in rule:
        return None

    raw_value = rule.get('zeroGuardAbs')

    if _is_missing_value(raw_value):
        return None

    try:
        parsed = abs(float(raw_value))
    except (TypeError, ValueError):
        return None

    return parsed if parsed > 0 else None


def should_skip_dynamic_threshold(rule: dict, current_value: float, ref_value: float) -> bool:
    guard_abs = get_zero_guard_abs(rule)
    if guard_abs is None:
        return False
    return abs(ref_value) <= guard_abs or abs(current_value) <= guard_abs


def should_skip_threshold_for_zero_guard(rule: dict, current_value: float) -> bool:
    guard_abs = get_zero_guard_abs(rule)
    if guard_abs is None:
        return False
    return abs(current_value) <= guard_abs


def get_threshold_alarm_level(
    value: Any,
    rule: Optional[dict],
    row_context: Any = None,
    ref_value_resolver: Optional[Callable[[Any, dict], Any]] = None,
) -> Optional[str]:
    """Return critical/warning when a threshold is hit, otherwise None."""
    if _is_missing_value(value) or not rule or rule.get('enabled', True) is False:
        return None

    try:
        numeric_value = float(value)
    except (ValueError, TypeError):
        return None

    if should_skip_threshold_for_zero_guard(rule, numeric_value):
        return None

    threshold_mode = str(rule.get('thresholdMode') or 'fixed').lower()

    if threshold_mode == 'dynamic':
        ref_field = rule.get('refField')
        if not ref_field:
            return None

        if ref_value_resolver is not None:
            ref_value = ref_value_resolver(row_context, rule)
        elif hasattr(row_context, 'get'):
            ref_value = row_context.get(ref_field)
        else:
            ref_value = None

        if _is_missing_value(ref_value):
            return None

        try:
            ref_numeric_value = float(ref_value)
        except (ValueError, TypeError):
            return None

        if should_skip_dynamic_threshold(rule, numeric_value, ref_numeric_value):
            return None

        warning_min = ref_numeric_value - float(rule['warningOffsetMin']) if rule.get('warningOffsetMin') is not None else None
        warning_max = ref_numeric_value + float(rule['warningOffsetMax']) if rule.get('warningOffsetMax') is not None else None
        critical_min = ref_numeric_value - float(rule['criticalOffsetMin']) if rule.get('criticalOffsetMin') is not None else None
        critical_max = ref_numeric_value + float(rule['criticalOffsetMax']) if rule.get('criticalOffsetMax') is not None else None
    else:
        warning_min = rule.get('warningMin')
        warning_max = rule.get('warningMax')
        critical_min = rule.get('criticalMin')
        critical_max = rule.get('criticalMax')

    if critical_min is not None and numeric_value < float(critical_min):
        return 'critical'
    if critical_max is not None and numeric_value > float(critical_max):
        return 'critical'
    if warning_min is not None and numeric_value < float(warning_min):
        return 'warning'
    if warning_max is not None and numeric_value > float(warning_max):
        return 'warning'

    return None
