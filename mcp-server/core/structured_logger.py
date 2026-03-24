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

import logging
import json
from datetime import datetime
from typing import Optional, Dict, Any
import uuid


class StructuredLogger:
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.logger = logging.getLogger(service_name)
        self.logger.setLevel(logging.INFO)

        # Console handler with simple format (Docker captures this)
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        self.logger.addHandler(handler)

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
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "service": self.service_name,
            "request_id": request_id or "unknown",
            "level": level,
            "event": event,
        }

        if duration_ms is not None:
            log_entry["duration_ms"] = round(duration_ms, 2)

        if details:
            log_entry["details"] = details

        log_message = json.dumps(log_entry)

        if level == "ERROR":
            self.logger.error(log_message)
        elif level == "WARN":
            self.logger.warning(log_message)
        else:
            self.logger.info(log_message)

    def info(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("INFO", event, request_id, duration_ms, details)

    def error(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("ERROR", event, request_id, duration_ms, details)

    def warn(
        self,
        event: str,
        request_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict] = None,
    ):
        self.log("WARN", event, request_id, duration_ms, details)


# Global logger instance for the MCP server
logger = StructuredLogger("mcp-server")
