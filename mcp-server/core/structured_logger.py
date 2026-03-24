"""
Structured Logging Utility

Implements unified JSON logging format across all services:
{
  "timestamp": "2026-03-13T10:30:45.123Z",
  "service": "mcp-server",
  "request_id": "abc-123-def",
  "level": "INFO",
  "event": "tool_invoked",
  "duration_ms": 1250,
  "details": {}
}

Required fields: timestamp, service, request_id, level, event
Optional: duration_ms, details

Use request IDs to trace queries across the entire system.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional


class StructuredLogger:
    _LEVEL_TO_LOGGING = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARN": logging.WARNING,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    def __init__(self, service_name: str):
        self.service_name = service_name
        self.logger = logging.getLogger(service_name)
        # INFO default: DEBUG events (e.g. per-request DB session traces) stay off unless level is raised.
        self.logger.setLevel(logging.INFO)

        # Avoid duplicate handlers if StructuredLogger is constructed more than once
        # for the same logger name (e.g. tests, reloads).
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            self.logger.addHandler(handler)
            self.logger.propagate = False

    def log(
        self,
        level: str,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """Log structured JSON message"""
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "service": self.service_name,
            "request_id": request_id or "unknown",
            "level": level.upper(),
            "event": event,
        }

        if duration_ms is not None:
            log_entry["duration_ms"] = round(duration_ms, 2)

        if details:
            log_entry["details"] = details

        log_message = json.dumps(log_entry)
        numeric = self._LEVEL_TO_LOGGING.get(level.upper(), logging.INFO)
        self.logger.log(numeric, log_message)

    def debug(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("DEBUG", event, request_id, duration_ms, details)

    def info(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("INFO", event, request_id, duration_ms, details)

    def warn(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("WARN", event, request_id, duration_ms, details)

    def error(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("ERROR", event, request_id, duration_ms, details)

    def critical(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("CRITICAL", event, request_id, duration_ms, details)


# Global logger instance for the MCP server
logger = StructuredLogger("mcp-server")
