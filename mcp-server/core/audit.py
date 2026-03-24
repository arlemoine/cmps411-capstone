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
"""

from datetime import datetime
from typing import Optional
from .structured_logger import logger

# Use the global logger instance from structured_logger
# This ensures consistent JSON format: timestamp, service, request_id, level, event, details


def log_phi_access(
    user_id: str,
    action: str,
    resource: str,
    patient_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    success: bool = True,
    error_message: Optional[str] = None,
    request_id: Optional[str] = None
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
        error_message: If failed, why it failed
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
    details = {
        "event_type": "phi_access",
        "user_id": user_id,
        "action": action,
        "resource": resource,
        "patient_id": patient_id,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "success": success,
        "error_message": error_message
    }

    # Remove None values from details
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
    request_id: Optional[str] = None
) -> None:
    """
    Log authentication-related events.

    Args:
        user_id: User attempting authentication
        event: Type of event (login, logout, token_refresh, unauthorized_access)
        ip_address: Where the request came from
        success: Whether authentication succeeded
        reason: If failed, why (invalid_token, expired_token, etc.)
        request_id: Request ID for tracing (optional)
    """
    details = {
        "event_type": "authentication",
        "user_id": user_id,
        "event": event,
        "ip_address": ip_address,
        "success": success,
        "reason": reason
    }

    # Remove None values from details
    details = {k: v for k, v in details.items() if v is not None}

    if success:
        logger.info("authentication", request_id=request_id, details=details)
    else:
        logger.warn("authentication_failed", request_id=request_id, details=details)


def log_system_event(
    event: str,
    details: dict,
    level: str = "info",
    request_id: Optional[str] = None
) -> None:
    """
    Log system-level events.

    Args:
        event: Event type (startup, shutdown, error, health_check)
        details: Additional event details
        level: Log level (debug, info, warning, error, critical)
        request_id: Request ID for tracing (optional)
    """
    # Add event_type to details
    log_details = {"event_type": "system", **details}
    
    # Map level string to logger method
    if level == "error":
        logger.error(event, request_id=request_id, details=log_details)
    elif level == "warn" or level == "warning":
        logger.warn(event, request_id=request_id, details=log_details)
    elif level == "debug":
        # StructuredLogger doesn't have debug, use info instead
        logger.info(event, request_id=request_id, details=log_details)
    else:  # info, critical, etc.
        logger.info(event, request_id=request_id, details=log_details)
