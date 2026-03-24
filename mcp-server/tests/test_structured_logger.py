"""Unit tests for StructuredLogger."""

import json
import logging
from io import StringIO

import pytest

from core.structured_logger import StructuredLogger


@pytest.mark.unit
def test_log_emits_valid_json_with_utc_timestamp():
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    name = "test-structured-logger-json"
    lg = logging.getLogger(name)
    lg.handlers.clear()
    lg.setLevel(logging.DEBUG)
    lg.addHandler(handler)
    lg.propagate = False

    sl = StructuredLogger.__new__(StructuredLogger)
    sl.service_name = name
    sl.logger = lg

    sl.log("INFO", "test_event", request_id="req-1", details={"k": "v"})

    line = stream.getvalue().strip()
    data = json.loads(line)
    assert data["event"] == "test_event"
    assert data["request_id"] == "req-1"
    assert data["level"] == "INFO"
    assert data["service"] == name
    assert data["details"] == {"k": "v"}
    assert data["timestamp"].endswith("Z")
    assert "T" in data["timestamp"]


@pytest.mark.unit
def test_no_duplicate_handlers_on_same_logger_name():
    name = "test-dup-handler-logger"
    base = logging.getLogger(name)
    base.handlers.clear()

    StructuredLogger(name)
    StructuredLogger(name)

    assert len(base.handlers) == 1


@pytest.mark.unit
def test_debug_and_critical_levels():
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    name = "test-levels-logger"
    base = logging.getLogger(name)
    base.handlers.clear()
    base.setLevel(logging.DEBUG)
    base.addHandler(handler)
    base.propagate = False

    sl = StructuredLogger.__new__(StructuredLogger)
    sl.service_name = name
    sl.logger = base

    sl.debug("dbg", details={"x": 1})
    sl.critical("crit", details={"y": 2})

    lines = [json.loads(l) for l in stream.getvalue().strip().splitlines()]
    assert lines[0]["level"] == "DEBUG"
    assert lines[0]["event"] == "dbg"
    assert lines[1]["level"] == "CRITICAL"
    assert lines[1]["event"] == "crit"
