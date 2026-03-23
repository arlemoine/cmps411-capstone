"""Unit tests for observability helpers."""

import json
import logging
from io import StringIO

import pytest

import observability as obs


@pytest.fixture(autouse=True)
def reset_request_context():
    obs.clear_request_context()
    obs.clear_event_capture()
    yield
    obs.clear_request_context()
    obs.clear_event_capture()


def _make_logger(name: str) -> tuple[logging.Logger, StringIO]:
    stream = StringIO()
    logger = logging.getLogger(name)
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(logging.StreamHandler(stream))
    return logger, stream


class TestObservabilityConfig:

    def test_load_observability_config_defaults(self):
        cfg = obs.load_observability_config(env={})

        assert cfg.log_target == obs.ObsLogTarget.CONTAINER_AND_RESPONSE
        assert cfg.enabled is True
        assert cfg.sample_rate == 1.0
        assert cfg.environment == "development"

    def test_load_observability_config_parses_target(self):
        cfg = obs.load_observability_config(
            env={
                "OBS_LOG_TARGET": "container+cloudwatch",
                "OBSERVABILITY_ENV": "production",
            }
        )

        assert cfg.log_target == obs.ObsLogTarget.CONTAINER_AND_CLOUDWATCH
        assert cfg.enabled is True
        assert cfg.sample_rate == 1.0  # Derived from environment, not env var
        assert cfg.environment == "production"

    def test_load_observability_config_parses_response_target(self):
        cfg = obs.load_observability_config(
            env={
                "OBS_LOG_TARGET": "container+response",
                "OBSERVABILITY_ENV": "test",
            }
        )

        assert cfg.log_target == obs.ObsLogTarget.CONTAINER_AND_RESPONSE
        assert cfg.enabled is True

    def test_load_observability_config_parses_off_target(self):
        cfg = obs.load_observability_config(
            env={
                "OBS_LOG_TARGET": "off",
            }
        )

        assert cfg.log_target == obs.ObsLogTarget.OFF
        assert cfg.enabled is False

    def test_load_observability_config_rejects_legacy_local_alias(self):
        cfg = obs.load_observability_config(
            env={
                "OBS_LOG_TARGET": "local",
            }
        )

        assert cfg.log_target == obs.ObsLogTarget.CONTAINER_AND_RESPONSE
        assert cfg.enabled is True

    def test_load_observability_config_invalid_target_defaults_to_response_mode(self):
        cfg = obs.load_observability_config(
            env={
                "OBS_LOG_TARGET": "not-a-target",
                "OBSERVABILITY_ENV": "test",
            }
        )

        assert cfg.log_target == obs.ObsLogTarget.CONTAINER_AND_RESPONSE
        assert cfg.enabled is True

    def test_derive_sample_rate_from_environment(self):
        # Sample rate is derived from environment; currently all return 1.0
        assert obs._derive_sample_rate("development") == 1.0
        assert obs._derive_sample_rate("production") == 1.0
        assert obs._derive_sample_rate("test") == 1.0


class TestRequestContext:

    def test_set_and_get_request_context(self):
        obs.set_request_context(request_id="req-123", conversation_id="conv-abc")

        assert obs.get_request_context() == {
            "request_id": "req-123",
            "conversation_id": "conv-abc",
        }

    def test_set_conversation_id_only(self):
        obs.set_request_context(request_id="req-123")
        obs.set_conversation_id("conv-updated")

        assert obs.get_request_context() == {
            "request_id": "req-123",
            "conversation_id": "conv-updated",
        }

    def test_clear_request_context(self):
        obs.set_request_context(request_id="req-123", conversation_id="conv-abc")
        obs.clear_request_context()

        assert obs.get_request_context() == {}


class TestSampling:

    def test_should_emit_with_boundaries(self):
        assert obs.should_emit(0.0) is False
        assert obs.should_emit(1.0) is True

    def test_should_emit_with_random_value(self):
        assert obs.should_emit(0.5, random_value=0.1) is True
        assert obs.should_emit(0.5, random_value=0.8) is False


class TestEmitEvent:

    def test_emit_event_outputs_expected_payload(self):
        logger, stream = _make_logger("test.observability.event")
        cfg = obs.ObservabilityConfig(
            log_target=obs.ObsLogTarget.CONTAINER,
            sample_rate=1.0,
            environment="test",
        )

        obs.set_request_context(request_id="req-1", conversation_id="conv-1")
        obs.emit_event(
            "request_start",
            fields={"stage": "query", "status": "ok"},
            logger=logger,
            config=cfg,
        )

        payload = json.loads(stream.getvalue().strip())
        assert payload["event"] == "request_start"
        assert payload["environment"] == "test"
        assert payload["request_id"] == "req-1"
        assert payload["conversation_id"] == "conv-1"
        assert payload["stage"] == "query"
        assert payload["status"] == "ok"
        assert "timestamp" in payload

    def test_emit_event_respects_sampling_gate(self):
        logger, stream = _make_logger("test.observability.event.sampling")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=0.25)

        obs.emit_event("sampled_event", logger=logger, config=cfg, random_value=0.9)

        assert stream.getvalue() == ""

    def test_emit_event_skips_when_disabled(self):
        logger, stream = _make_logger("test.observability.event.disabled")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.OFF, sample_rate=1.0)

        obs.emit_event("disabled_event", logger=logger, config=cfg)

        assert stream.getvalue() == ""

    def test_emit_event_rejects_reserved_key_collision(self):
        logger, stream = _make_logger("test.observability.event.collision")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=1.0)

        with pytest.raises(ValueError, match="reserved keys"):
            obs.emit_event(
                "test_event",
                fields={"event": "bad_override"},
                logger=logger,
                config=cfg,
            )

        with pytest.raises(ValueError, match="reserved keys"):
            obs.emit_event(
                "test_event",
                fields={"timestamp": "bad_override", "environment": "bad"},
                logger=logger,
                config=cfg,
            )


class TestEventCapture:

    def test_event_capture_collects_emitted_payloads(self):
        logger, _ = _make_logger("test.observability.capture")
        cfg = obs.ObservabilityConfig(
            log_target=obs.ObsLogTarget.CONTAINER,
            sample_rate=1.0,
            environment="test",
        )

        obs.set_request_context(request_id="req-cap", conversation_id="conv-cap")
        obs.start_event_capture(max_events=5)
        obs.emit_event(
            "capture_event",
            fields={"stage": "capture", "status": "ok"},
            logger=logger,
            config=cfg,
        )

        events = obs.get_captured_events()
        assert len(events) == 1
        assert events[0]["event"] == "capture_event"
        assert events[0]["stage"] == "capture"
        assert events[0]["request_id"] == "req-cap"
        assert events[0]["conversation_id"] == "conv-cap"

    def test_event_capture_cap_adds_truncation_marker(self):
        logger, _ = _make_logger("test.observability.capture.truncate")
        cfg = obs.ObservabilityConfig(
            log_target=obs.ObsLogTarget.CONTAINER,
            sample_rate=1.0,
            environment="test",
        )

        obs.set_request_context(request_id="req-cap", conversation_id="conv-cap")
        obs.start_event_capture(max_events=2)
        obs.emit_event("event_1", logger=logger, config=cfg)
        obs.emit_event("event_2", logger=logger, config=cfg)
        obs.emit_event("event_3", logger=logger, config=cfg)
        obs.emit_event("event_4", logger=logger, config=cfg)

        events = obs.get_captured_events()
        assert len(events) == 3
        assert events[0]["event"] == "event_1"
        assert events[1]["event"] == "event_2"
        assert events[2]["event"] == "orchestrator.debug.events.truncated"
        assert events[2]["captured_event_limit"] == 2
        assert events[2]["total_events_seen"] == 3

    def test_start_event_capture_rejects_invalid_cap(self):
        with pytest.raises(ValueError, match="greater than zero"):
            obs.start_event_capture(max_events=0)


class TestEmitMetric:

    def test_emit_metric_outputs_emf_payload(self):
        logger, stream = _make_logger("test.observability.metric")
        cfg = obs.ObservabilityConfig(
            log_target=obs.ObsLogTarget.CONTAINER,
            sample_rate=1.0,
            environment="test",
        )

        obs.set_request_context(request_id="req-2", conversation_id="conv-2")
        obs.emit_metric(
            "QueryLatencyMs",
            123.4,
            unit="Milliseconds",
            dimensions={"service": "orchestrator", "stage": "query"},
            fields={"status_class": "2xx"},
            logger=logger,
            config=cfg,
        )

        payload = json.loads(stream.getvalue().strip())
        assert payload["QueryLatencyMs"] == 123.4
        assert payload["service"] == "orchestrator"
        assert payload["stage"] == "query"
        assert payload["status_class"] == "2xx"
        assert payload["request_id"] == "req-2"
        assert payload["conversation_id"] == "conv-2"
        assert payload["environment"] == "test"
        assert "_aws" in payload
        # Namespace is hardcoded to DEFAULT_METRICS_NAMESPACE
        assert payload["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "HealthcareAI/Orchestrator"
        metric_def = payload["_aws"]["CloudWatchMetrics"][0]["Metrics"][0]
        assert metric_def["Name"] == "QueryLatencyMs"
        assert metric_def["Unit"] == "Milliseconds"

    def test_emit_metric_skips_when_target_is_off(self):
        logger, stream = _make_logger("test.observability.metric.disabled")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.OFF, sample_rate=1.0)

        obs.emit_metric("QueryCount", 1, logger=logger, config=cfg)

        assert stream.getvalue() == ""

    def test_emit_metric_rejects_reserved_key_in_dimensions(self):
        logger, stream = _make_logger("test.observability.metric.collision")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=1.0)

        with pytest.raises(ValueError, match="reserved keys"):
            obs.emit_metric(
                "TestMetric",
                1,
                dimensions={"_aws": "bad_override"},
                logger=logger,
                config=cfg,
            )

    def test_emit_metric_rejects_metric_name_in_dimensions(self):
        logger, stream = _make_logger("test.observability.metric.collision")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=1.0)

        with pytest.raises(ValueError, match="reserved keys"):
            obs.emit_metric(
                "TestMetric",
                1,
                dimensions={"TestMetric": "bad_override"},
                logger=logger,
                config=cfg,
            )

    def test_emit_metric_rejects_reserved_key_in_fields(self):
        logger, stream = _make_logger("test.observability.metric.collision")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=1.0)

        with pytest.raises(ValueError, match="reserved keys"):
            obs.emit_metric(
                "TestMetric",
                1,
                fields={"environment": "bad_override"},
                logger=logger,
                config=cfg,
            )

    def test_emit_metric_rejects_metric_name_in_fields(self):
        logger, stream = _make_logger("test.observability.metric.collision")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=1.0)

        with pytest.raises(ValueError, match="reserved keys"):
            obs.emit_metric(
                "TestMetric",
                1,
                fields={"TestMetric": "bad_override"},
                logger=logger,
                config=cfg,
            )

    def test_emit_metric_rejects_dimension_key_in_fields(self):
        logger, stream = _make_logger("test.observability.metric.collision")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=1.0)

        with pytest.raises(ValueError, match="reserved keys"):
            obs.emit_metric(
                "TestMetric",
                1,
                dimensions={"service": "orchestrator"},
                fields={"service": "bad_override"},
                logger=logger,
                config=cfg,
            )

    def test_emit_metric_rejects_non_finite_metric_value(self):
        logger, stream = _make_logger("test.observability.metric.non_finite")
        cfg = obs.ObservabilityConfig(log_target=obs.ObsLogTarget.CONTAINER, sample_rate=1.0)

        with pytest.raises(ValueError, match="must be finite"):
            obs.emit_metric("TestMetric", float("nan"), logger=logger, config=cfg)

        with pytest.raises(ValueError, match="must be finite"):
            obs.emit_metric("TestMetric", float("inf"), logger=logger, config=cfg)

        with pytest.raises(ValueError, match="must be finite"):
            obs.emit_metric("TestMetric", float("-inf"), logger=logger, config=cfg)


class TestStageTimer:

    def test_stage_timer_elapsed_ms(self, monkeypatch):
        values = iter([100.0, 100.250])
        monkeypatch.setattr(obs.time, "perf_counter", lambda: next(values))

        started = obs.stage_timer_start()
        elapsed = obs.stage_timer_elapsed_ms(started)

        assert elapsed == pytest.approx(250.0)
