"""
HIPAA Audit Logging

Logs all access to Protected Health Information (PHI) for HIPAA compliance.

Federal law requires:
- WHO accessed the data (user_id)
- WHAT data was accessed (resource, patient_id)
- WHEN it was accessed (timestamp)
- WHY it was accessed (action, purpose)
- WHERE it was accessed from (IP address)

Uses the unified StructuredLogger for consistent JSON format across services.

Raw exception or internal error strings must never be written to PHI audit records.
Use failure_category (or error_message to derive a bounded category only).
"""

from typing import Optional

from .structured_logger import logger

_FAILURE_CATEGORIES = frozenset(
    {
        "access_denied",
        "validation_error",
        "not_found",
        "rate_limited",
        "internal_error",
        "unknown",
    }
)


def _validate_required_audit_field(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string for HIPAA audit logging")
    return value.strip()


def _normalize_failure_category(category: Optional[str]) -> Optional[str]:
    if category is None:
        return None
    normalized = category.strip().lower()
    if normalized not in _FAILURE_CATEGORIES:
        return "unknown"
    return normalized


def _derive_failure_category(message: Optional[str]) -> Optional[str]:
    """
    Map free-form text to a bounded category for audit storage.

    The original message is never persisted — only the category is logged.
    """
    if message is None:
        return None
    text = str(message).strip()
    if not text:
        return None
    m = text.lower()
    if any(
        x in m
        for x in (
            "unauthorized",
            "forbidden",
            "permission denied",
            "access denied",
            "not allowed",
        )
    ):
        return "access_denied"
    if any(x in m for x in ("not found", "no such", "does not exist")):
        return "not_found"
    if any(x in m for x in ("invalid", "validation", "bad request", "malformed")):
        return "validation_error"
    if any(x in m for x in ("rate", "throttle", "too many")):
        return "rate_limited"
    return "internal_error"


def _resolve_phi_failure_category(
    success: bool,
    failure_category: Optional[str],
    error_message: Optional[str],
) -> Optional[str]:
    if success:
        return None
    if failure_category is not None:
        return _normalize_failure_category(failure_category)
    if error_message is not None:
        return _derive_failure_category(error_message)
    return "unknown"


def log_phi_access(
    user_id: str,
    action: str,
    resource: str,
    patient_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    success: bool = True,
    error_message: Optional[str] = None,
    failure_category: Optional[str] = None,
    request_id: Optional[str] = None,
) -> None:
    """
    Log access to Protected Health Information (PHI).

    This function creates an immutable audit trail required by HIPAA.

    Args:
        user_id: Who accessed the data (from JWT token)
        action: What action was performed (read, search, query)
        resource: What resource was accessed (patients, medications, labs)
        patient_id: Which patient's data was accessed (if applicable)
        ip_address: Where the request came from
        user_agent: Browser/client information
        success: Whether the access was successful
        error_message: If failed, optional hint — only used to derive failure_category;
            the raw string is never written to the audit log.
        failure_category: If failed, explicit category (preferred over error_message).
        request_id: Request ID for tracing (optional)

    Example:
        log_phi_access(
            user_id="dr_smith",
            action="read_medications",
            resource="medications",
            patient_id="uuid-123",
            ip_address="10.0.1.50",
            success=True,
            request_id="abc-123-def"
        )
    """
    uid = _validate_required_audit_field("user_id", user_id)
    act = _validate_required_audit_field("action", action)
    res = _validate_required_audit_field("resource", resource)

    category = _resolve_phi_failure_category(success, failure_category, error_message)

    details = {
        "event_type": "phi_access",
        "user_id": uid,
        "action": act,
        "resource": res,
        "patient_id": patient_id,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "success": success,
    }
    if category is not None:
        details["failure_category"] = category

    details = {k: v for k, v in details.items() if v is not None}

    if success:
        logger.info("phi_access", request_id=request_id, details=details)
    else:
        logger.warn("phi_access_failed", request_id=request_id, details=details)


def log_authentication_event(
    user_id: str,
    event: str,
    ip_address: Optional[str] = None,
    success: bool = True,
    reason: Optional[str] = None,
    request_id: Optional[str] = None,
) -> None:
    """
    Log authentication-related events.

    Args:
        user_id: User attempting authentication
        event: Type of event (login, logout, token_refresh, unauthorized_access)
        ip_address: Where the request came from
        success: Whether authentication succeeded
        reason: If failed, free-form reason — only a derived failure_category is stored
        request_id: Request ID for tracing (optional)
    """
    uid = _validate_required_audit_field("user_id", user_id)
    evt = _validate_required_audit_field("event", event)

    failure_cat: Optional[str] = None
    if not success:
        failure_cat = _derive_failure_category(reason) or "unknown"

    details = {
        "event_type": "authentication",
        "user_id": uid,
        "event": evt,
        "ip_address": ip_address,
        "success": success,
    }
    if failure_cat is not None:
        details["failure_category"] = failure_cat

    details = {k: v for k, v in details.items() if v is not None}

    if success:
        logger.info("authentication", request_id=request_id, details=details)
    else:
        logger.error("authentication_failed", request_id=request_id, details=details)


def log_system_event(
    event: str,
    details: dict,
    level: str = "info",
    request_id: Optional[str] = None,
) -> None:
    """
    Log system-level events.

    Args:
        event: Event type (startup, shutdown, error, health_check)
        details: Additional event details
        level: Log level (debug, info, warning, warn, error, critical)
        request_id: Request ID for tracing (optional)
    """
    evt = _validate_required_audit_field("event", event)
    log_details = {"event_type": "system", **details}

    level_lower = level.lower()
    if level_lower == "critical":
        logger.critical(evt, request_id=request_id, details=log_details)
    elif level_lower in ("error",):
        logger.error(evt, request_id=request_id, details=log_details)
    elif level_lower in ("warn", "warning"):
        logger.warn(evt, request_id=request_id, details=log_details)
    elif level_lower == "debug":
        logger.debug(evt, request_id=request_id, details=log_details)
    else:
        logger.info(evt, request_id=request_id, details=log_details)
