"""Unit tests for observability helpers."""

import json
import logging
from io import StringIO

import pytest

import observability as obs


@pytest.fixture(autouse=True)
def reset_request_context():
    obs.clear_request_context()
    yield
    obs.clear_request_context()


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

        assert cfg.enabled is False
        assert cfg.emf_enabled is False
        assert cfg.sample_rate == 1.0
        assert cfg.environment == "development"
        assert cfg.metrics_namespace == "HealthcareAI/Orchestrator"

    def test_load_observability_config_parses_values(self):
        cfg = obs.load_observability_config(
            env={
                "OBSERVABILITY_ENABLED": "true",
                "OBSERVABILITY_EMF_ENABLED": "1",
                "OBSERVABILITY_SAMPLE_RATE": "0.25",
                "OBSERVABILITY_ENV": "test",
                "OBSERVABILITY_METRICS_NAMESPACE": "Custom/NS",
            }
        )

        assert cfg.enabled is True
        assert cfg.emf_enabled is True
        assert cfg.sample_rate == 0.25
        assert cfg.environment == "test"
        assert cfg.metrics_namespace == "Custom/NS"

    def test_load_observability_config_clamps_sample_rate(self):
        cfg_low = obs.load_observability_config(env={"OBSERVABILITY_SAMPLE_RATE": "-2"})
        cfg_high = obs.load_observability_config(env={"OBSERVABILITY_SAMPLE_RATE": "3"})
        cfg_bad = obs.load_observability_config(env={"OBSERVABILITY_SAMPLE_RATE": "bad"})

        assert cfg_low.sample_rate == 0.0
        assert cfg_high.sample_rate == 1.0
        assert cfg_bad.sample_rate == 1.0

    def test_load_observability_config_rejects_non_finite_sample_rate(self):
        cfg_nan = obs.load_observability_config(env={"OBSERVABILITY_SAMPLE_RATE": "nan"})
        cfg_inf = obs.load_observability_config(env={"OBSERVABILITY_SAMPLE_RATE": "inf"})
        cfg_ninf = obs.load_observability_config(env={"OBSERVABILITY_SAMPLE_RATE": "-inf"})

        assert cfg_nan.sample_rate == 1.0
        assert cfg_inf.sample_rate == 1.0
        assert cfg_ninf.sample_rate == 1.0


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
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=False, sample_rate=1.0, environment="test")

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
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=False, sample_rate=0.25)

        obs.emit_event("sampled_event", logger=logger, config=cfg, random_value=0.9)

        assert stream.getvalue() == ""

    def test_emit_event_skips_when_disabled(self):
        logger, stream = _make_logger("test.observability.event.disabled")
        cfg = obs.ObservabilityConfig(enabled=False, emf_enabled=False, sample_rate=1.0)

        obs.emit_event("disabled_event", logger=logger, config=cfg)

        assert stream.getvalue() == ""

    def test_emit_event_rejects_reserved_key_collision(self):
        logger, stream = _make_logger("test.observability.event.collision")
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=False, sample_rate=1.0)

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


class TestEmitMetric:

    def test_emit_metric_outputs_emf_payload(self):
        logger, stream = _make_logger("test.observability.metric")
        cfg = obs.ObservabilityConfig(
            enabled=True,
            emf_enabled=True,
            sample_rate=1.0,
            environment="test",
            metrics_namespace="HealthcareAI/Test",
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
        assert payload["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "HealthcareAI/Test"
        metric_def = payload["_aws"]["CloudWatchMetrics"][0]["Metrics"][0]
        assert metric_def["Name"] == "QueryLatencyMs"
        assert metric_def["Unit"] == "Milliseconds"

    def test_emit_metric_skips_when_emf_disabled(self):
        logger, stream = _make_logger("test.observability.metric.disabled")
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=False, sample_rate=1.0)

        obs.emit_metric("QueryCount", 1, logger=logger, config=cfg)

        assert stream.getvalue() == ""

    def test_emit_metric_rejects_reserved_key_in_dimensions(self):
        logger, stream = _make_logger("test.observability.metric.collision")
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=True, sample_rate=1.0)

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
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=True, sample_rate=1.0)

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
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=True, sample_rate=1.0)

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
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=True, sample_rate=1.0)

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
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=True, sample_rate=1.0)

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
        cfg = obs.ObservabilityConfig(enabled=True, emf_enabled=True, sample_rate=1.0)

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
