"""
HIPAA Audit Logging

Logs all access to Protected Health Information (PHI) for HIPAA compliance.

Federal law requires:
- WHO accessed the data (user_id)
- WHAT data was accessed (resource, patient_id)
- WHEN it was accessed (timestamp)
- WHY it was accessed (action, purpose)
- WHERE it was accessed from (IP address)
"""

import structlog
import json
from datetime import datetime
from typing import Optional

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer()  # Output as JSON for easy parsing
    ]
)

logger = structlog.get_logger(__name__)


def log_phi_access(
    user_id: str,
    action: str,
    resource: str,
    patient_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    success: bool = True,
    error_message: Optional[str] = None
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

    Example:
        log_phi_access(
            user_id="dr_smith",
            action="read_medications",
            resource="medications",
            patient_id="uuid-123",
            ip_address="10.0.1.50",
            success=True
        )
    """
    log_entry = {
        "event_type": "phi_access",
        "timestamp": datetime.utcnow().isoformat(),
        "user_id": user_id,
        "action": action,
        "resource": resource,
        "patient_id": patient_id,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "success": success,
        "error_message": error_message
    }

    if success:
        logger.info("PHI Access", **log_entry)
    else:
        logger.warning("PHI Access Failed", **log_entry)


def log_authentication_event(
    user_id: str,
    event: str,
    ip_address: Optional[str] = None,
    success: bool = True,
    reason: Optional[str] = None
) -> None:
    """
    Log authentication-related events.

    Args:
        user_id: User attempting authentication
        event: Type of event (login, logout, token_refresh, unauthorized_access)
        ip_address: Where the request came from
        success: Whether authentication succeeded
        reason: If failed, why (invalid_token, expired_token, etc.)
    """
    log_entry = {
        "event_type": "authentication",
        "timestamp": datetime.utcnow().isoformat(),
        "user_id": user_id,
        "event": event,
        "ip_address": ip_address,
        "success": success,
        "reason": reason
    }

    if success:
        logger.info("Authentication Event", **log_entry)
    else:
        logger.warning("Authentication Failed", **log_entry)


def log_system_event(
    event: str,
    details: dict,
    level: str = "info"
) -> None:
    """
    Log system-level events.

    Args:
        event: Event type (startup, shutdown, error, health_check)
        details: Additional event details
        level: Log level (debug, info, warning, error, critical)
    """
    log_entry = {
        "event_type": "system",
        "timestamp": datetime.utcnow().isoformat(),
        **details
    }

    log_func = getattr(logger, level, logger.info)
    log_func(event, **log_entry)
