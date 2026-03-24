"""Unit tests for HIPAA audit helpers."""

from unittest.mock import patch

import pytest

from core.audit import (
    log_authentication_event,
    log_phi_access,
    log_system_event,
)


@pytest.mark.unit
@pytest.mark.hipaa
def test_log_phi_access_rejects_empty_required_fields():
    with pytest.raises(ValueError, match="user_id"):
        log_phi_access("", action="a", resource="r")
    with pytest.raises(ValueError, match="action"):
        log_phi_access("u", action="  ", resource="r")
    with pytest.raises(ValueError, match="resource"):
        log_phi_access("u", action="a", resource="")


@pytest.mark.unit
@pytest.mark.hipaa
@patch("core.audit.logger")
def test_log_phi_access_never_logs_raw_error_message(mock_logger):
    log_phi_access(
        user_id="u1",
        action="read",
        resource="patients",
        success=False,
        error_message="internal: connection failed at 10.0.0.5:5432 secret=x",
    )
    details = mock_logger.warn.call_args[1]["details"]
    assert "error_message" not in details
    assert "connection failed" not in str(details)
    assert details["failure_category"] == "internal_error"


@pytest.mark.unit
@pytest.mark.hipaa
@patch("core.audit.logger")
def test_log_phi_access_failure_category_override(mock_logger):
    log_phi_access(
        user_id="u1",
        action="read",
        resource="patients",
        success=False,
        failure_category="access_denied",
        error_message="ignored detail",
    )
    details = mock_logger.warn.call_args[1]["details"]
    assert details["failure_category"] == "access_denied"


@pytest.mark.unit
@pytest.mark.hipaa
@patch("core.audit.logger")
def test_log_authentication_failure_uses_error_level(mock_logger):
    log_authentication_event(
        user_id="u1",
        event="login",
        success=False,
        reason="upstream idp timeout at 10.0.0.1",
    )
    mock_logger.error.assert_called_once()
    details = mock_logger.error.call_args[1]["details"]
    assert "reason" not in details
    assert "10.0.0.1" not in str(details)
    assert details["failure_category"] == "internal_error"


@pytest.mark.unit
@patch("core.audit.logger")
def test_log_system_event_critical_not_downgraded_to_info(mock_logger):
    log_system_event("sys_alert", {"k": 1}, level="critical")
    mock_logger.critical.assert_called_once_with(
        "sys_alert", request_id=None, details={"event_type": "system", "k": 1}
    )


@pytest.mark.unit
@patch("core.audit.logger")
def test_log_system_event_debug(mock_logger):
    log_system_event("trace", {"step": 2}, level="debug")
    mock_logger.debug.assert_called_once()
