"""Observability helpers for structured events and CloudWatch EMF metrics.

This module is intentionally framework-agnostic so it can be used from
FastAPI endpoints and service classes without creating circular imports.
"""

from __future__ import annotations

import json
import logging
import math
import os
import random
import time
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping

DEFAULT_ENVIRONMENT = "development"
DEFAULT_METRICS_NAMESPACE = "HealthcareAI/Orchestrator"


class ObsLogTarget(str, Enum):
    """Routing mode for observability log writes."""

    OFF = "off"
    LOCAL = "local"
    CLOUDWATCH = "cloudwatch"
    LOCAL_AND_CLOUDWATCH = "local+cloudwatch"


_DEFAULT_LOG_TARGET = ObsLogTarget.LOCAL

_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
_conversation_id_var: ContextVar[str | None] = ContextVar("conversation_id", default=None)

_RESERVED_EVENT_KEYS = frozenset({
    "event",
    "timestamp",
    "environment",
    "request_id",
    "conversation_id",
})

_RESERVED_METRIC_KEYS = frozenset({
    "_aws",
    "environment",
    "metric_name",
    "request_id",
    "conversation_id",
})


@dataclass(frozen=True)
class ObservabilityConfig:
    """Runtime configuration for observability emitters.

    Metrics namespace is hardcoded to 'HealthcareAI/Orchestrator' and should not be varied per environment.
    Sample rate is derived from the environment name, not configurable via env vars.
    """

    log_target: ObsLogTarget = _DEFAULT_LOG_TARGET
    sample_rate: float = 1.0
    environment: str = DEFAULT_ENVIRONMENT

    @property
    def enabled(self) -> bool:
        return self.log_target != ObsLogTarget.OFF


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default

    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False

    return default


def _parse_log_target(value: str | None) -> ObsLogTarget | None:
    if value is None:
        return None

    normalized = value.strip().lower()
    for target in ObsLogTarget:
        if target.value == normalized:
            return target
    return None


def _derive_legacy_log_target(source: Mapping[str, str]) -> ObsLogTarget | None:
    legacy_enabled = source.get("OBSERVABILITY_ENABLED")
    legacy_emf_enabled = source.get("OBSERVABILITY_EMF_ENABLED")

    if legacy_enabled is None and legacy_emf_enabled is None:
        return None

    return ObsLogTarget.LOCAL if _parse_bool(legacy_enabled, default=False) else ObsLogTarget.OFF


def _derive_sample_rate(environment: str) -> float:
    """Derive sample rate from environment.

    For now, all environments use 1.0 (100% sampling).
    This can be tuned later (e.g., production: 0.1 at high traffic)
    without requiring env var changes.
    """
    return 1.0


def load_observability_config(env: Mapping[str, str] | None = None) -> ObservabilityConfig:
    """Build ObservabilityConfig from environment variables.

        Preferred env var:
            - OBS_LOG_TARGET: one of 'off', 'local', 'cloudwatch', 'local+cloudwatch'

        Transitional fallback (legacy):
            - OBSERVABILITY_ENABLED and OBSERVABILITY_EMF_ENABLED are still accepted if OBS_LOG_TARGET is unset.
                Legacy semantics map to: enabled=true -> 'local', enabled=false -> 'off'.

        Optional env var:
      - OBSERVABILITY_ENV: environment name (e.g., 'development', 'production')

    Not configurable (hardcoded):
      - Metrics namespace: 'HealthcareAI/Orchestrator'
      - Sample rate: Derived from environment name (currently 1.0 for all)
    """
    source = env if env is not None else os.environ
    environment = source.get("OBSERVABILITY_ENV", DEFAULT_ENVIRONMENT)

    raw_target = source.get("OBS_LOG_TARGET")
    log_target = _parse_log_target(raw_target)
    if log_target is None:
        if raw_target is not None:
            logging.getLogger("orchestrator.observability").warning(
                "Invalid OBS_LOG_TARGET=%r; defaulting to %s",
                raw_target,
                _DEFAULT_LOG_TARGET.value,
            )
            log_target = _DEFAULT_LOG_TARGET
        else:
            log_target = _derive_legacy_log_target(source) or _DEFAULT_LOG_TARGET

    return ObservabilityConfig(
        log_target=log_target,
        sample_rate=_derive_sample_rate(environment),
        environment=environment,
    )


def set_request_context(
    request_id: str | None = None,
    conversation_id: str | None = None,
) -> None:
    """Set request-scoped correlation context."""
    if request_id is not None:
        _request_id_var.set(request_id)
    if conversation_id is not None:
        _conversation_id_var.set(conversation_id)


def set_conversation_id(conversation_id: str) -> None:
    """Update only the conversation_id in context."""
    _conversation_id_var.set(conversation_id)


def get_request_context() -> dict[str, str]:
    """Return current request-scoped context fields."""
    context: dict[str, str] = {}
    request_id = _request_id_var.get()
    conversation_id = _conversation_id_var.get()

    if request_id:
        context["request_id"] = request_id
    if conversation_id:
        context["conversation_id"] = conversation_id

    return context


def clear_request_context() -> None:
    """Clear all request-scoped context fields."""
    _request_id_var.set(None)
    _conversation_id_var.set(None)


def should_emit(sample_rate: float, random_value: float | None = None) -> bool:
    """Sampling gate for event and metric emission."""
    if sample_rate <= 0.0:
        return False
    if sample_rate >= 1.0:
        return True

    value = random.random() if random_value is None else random_value
    return value < sample_rate


def stage_timer_start() -> float:
    """Start a monotonic timer."""
    return time.perf_counter()


def stage_timer_elapsed_ms(start_time: float) -> float:
    """Return elapsed milliseconds from a monotonic start time."""
    elapsed = (time.perf_counter() - start_time) * 1000.0
    return elapsed if elapsed >= 0 else 0.0


def _utc_iso_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _emit_json_log(
    payload: Mapping[str, Any],
    logger: logging.Logger | None = None,
    level: str = "info",
) -> None:
    target_logger = logger or logging.getLogger("orchestrator.observability")
    log_method = getattr(target_logger, level.lower(), target_logger.info)
    log_method(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str))


def emit_event(
    event_name: str,
    *,
    fields: Mapping[str, Any] | None = None,
    logger: logging.Logger | None = None,
    level: str = "info",
    config: ObservabilityConfig | None = None,
    random_value: float | None = None,
) -> None:
    """Emit one structured JSON observability event."""
    cfg = config or load_observability_config()
    if not cfg.enabled or not should_emit(cfg.sample_rate, random_value=random_value):
        return

    payload: dict[str, Any] = {
        "event": event_name,
        "timestamp": _utc_iso_timestamp(),
        "environment": cfg.environment,
    }
    payload.update(get_request_context())
    if fields:
        collision_keys = set(fields.keys()) & _RESERVED_EVENT_KEYS
        if collision_keys:
            raise ValueError(f"fields contains reserved keys: {collision_keys}")
        payload.update(dict(fields))

    _emit_json_log(payload, logger=logger, level=level)


def emit_metric(
    metric_name: str,
    value: float | int,
    *,
    unit: str = "Count",
    dimensions: Mapping[str, str] | None = None,
    fields: Mapping[str, Any] | None = None,
    logger: logging.Logger | None = None,
    config: ObservabilityConfig | None = None,
    namespace: str | None = None,
    random_value: float | None = None,
) -> None:
    """Emit one CloudWatch EMF metric payload as structured JSON log."""
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(
            f"emit_metric: metric value must be finite, got {value!r} for '{metric_name}'"
        )

    cfg = config or load_observability_config()
    if not cfg.enabled:
        return
    if not should_emit(cfg.sample_rate, random_value=random_value):
        return

    dim_map = dict(dimensions or {})
    reserved_plus_metric = _RESERVED_METRIC_KEYS | {metric_name}

    # Check reserved keys in dimensions
    collision_keys = set(dim_map.keys()) & reserved_plus_metric
    if collision_keys:
        raise ValueError(f"dimensions contains reserved keys: {collision_keys}")

    dim_keys = sorted(dim_map.keys())

    payload: dict[str, Any] = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": namespace or DEFAULT_METRICS_NAMESPACE,
                    "Dimensions": [dim_keys] if dim_keys else [[]],
                    "Metrics": [{"Name": metric_name, "Unit": unit}],
                }
            ],
        },
        "environment": cfg.environment,
        metric_name: value,
    }
    payload.update(dim_map)
    payload.update(get_request_context())
    if fields:
        # Check reserved keys and dimension keys in fields
        reserved_plus_metric_and_dims = reserved_plus_metric | set(dim_map.keys())
        collision_keys = set(fields.keys()) & reserved_plus_metric_and_dims
        if collision_keys:
            raise ValueError(f"fields contains reserved keys: {collision_keys}")
        payload.update(dict(fields))

    _emit_json_log(payload, logger=logger, level="info")


__all__ = [
    "DEFAULT_ENVIRONMENT",
    "DEFAULT_METRICS_NAMESPACE",
    "ObsLogTarget",
    "ObservabilityConfig",
    "clear_request_context",
    "emit_event",
    "emit_metric",
    "get_request_context",
    "load_observability_config",
    "set_conversation_id",
    "set_request_context",
    "should_emit",
    "stage_timer_elapsed_ms",
    "stage_timer_start",
]
