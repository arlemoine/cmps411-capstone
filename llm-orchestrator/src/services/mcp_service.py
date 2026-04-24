"""MCP service — HTTP client for the MCP server's tool endpoints.

Maintains a hardcoded registry of Bedrock-compatible tool definitions for all
VA healthcare tools exposed by the MCP server. The registry is used by
QueryRouter to build the toolConfig sent to Claude.
"""

import copy
import logging
from urllib.parse import quote

import httpx
from observability import (
    ObservabilityConfig,
    emit_event,
    emit_metric,
    stage_timer_elapsed_ms,
    stage_timer_start,
)

logger = logging.getLogger("orchestrator.mcp")


class MCPServiceError(Exception):
    """Raised for unrecoverable MCP service errors (bad tool name, HTTP errors, etc.)."""


# ── Tool Registry ─────────────────────────────────────────────────────────────
#
# Each entry defines:
#   "spec"              — Bedrock toolSpec dict (what Claude sees and uses)
#   "endpoint_template" — URL path; use {param_name} for path parameters
#   "path_params"       — input keys that become URL path segments; all other
#                         input keys are forwarded as HTTP query parameters

_TOOL_REGISTRY = [
    {
        "spec": {
            "toolSpec": {
                "name": "get_patients_by_age",
                "description": (
                    "Search for patients filtered by age range, gender, or state. "
                    "Returns basic demographics including patient IDs needed for follow-up queries."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "min_age": {"type": "integer", "description": "Minimum age (inclusive), default 0"},
                            "max_age": {"type": "integer", "description": "Maximum age (inclusive), default 150"},
                            "gender": {"type": "string", "description": "Filter by gender: Male or Female"},
                            "state": {"type": "string", "description": "Filter by 2-letter US state code, e.g. LA"},
                            "limit": {"type": "integer", "description": "Max results, default 50, max 200"},
                        },
                        "required": [],
                    }
                },
            }
        },
        "endpoint_template": "/tools/get_patients_by_age",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "search_patients",
                "description": (
                    "Search for patients by name or MRN. "
                    "Returns basic demographics for matching patients."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "q": {"type": "string", "description": "Search query — partial first name, last name, or MRN"},
                            "limit": {"type": "integer", "description": "Max results, default 20, max 50"},
                        },
                        "required": ["q"],
                    }
                },
            }
        },
        "endpoint_template": "/tools/search_patients",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "get_all_patients",
                "description": "Get a full list of all patients ordered by name.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "limit": {"type": "integer", "description": "Max results, default 50, max 200"},
                        },
                        "required": [],
                    }
                },
            }
        },
        "endpoint_template": "/tools/get_all_patients",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "get_patient_full_info",
                "description": (
                    "Get comprehensive information about one patient: demographics, VA eligibility, "
                    "active medications, recent lab results, active diagnoses, and recent vital signs. "
                    "Requires a patient_id UUID obtained from a patient search tool."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "patient_id": {"type": "string", "description": "Patient UUID from a prior search"},
                        },
                        "required": ["patient_id"],
                    }
                },
            }
        },
        "endpoint_template": "/tools/get_patient_full_info/{patient_id}",
        "path_params": ["patient_id"],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "search_veterans_by_exposure",
                "description": (
                    "Find veterans with a specific toxic exposure record "
                    "(Agent Orange, burn pits / toxic airborne hazards, Camp Lejeune, "
                    "ionizing radiation, POW, MST)."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "exposure_type": {
                                "type": "string",
                                "description": (
                                    "One of: AGENT_ORANGE, TOXIC_AIRBORNE_HAZARDS, CAMP_LEJEUNE, "
                                    "IONIZING_RADIATION, COMBAT_VETERAN, POW, MST"
                                ),
                            },
                            "verified_only": {
                                "type": "boolean",
                                "description": "Only return verified exposures, default false",
                            },
                            "limit": {"type": "integer", "description": "Max results, default 50, max 200"},
                        },
                        "required": ["exposure_type"],
                    }
                },
            }
        },
        "endpoint_template": "/tools/search_veterans_by_exposure",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "get_patient_sc_disabilities",
                "description": (
                    "Get all service-connected disabilities for a veteran, "
                    "with individual ratings and the combined percentage."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "patient_id": {"type": "string", "description": "Patient UUID"},
                        },
                        "required": ["patient_id"],
                    }
                },
            }
        },
        "endpoint_template": "/tools/get_patient_sc_disabilities/{patient_id}",
        "path_params": ["patient_id"],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "find_high_priority_veterans_overdue",
                "description": (
                    "Find high-priority veterans (by VA priority group) who are overdue for medical visits. "
                    "Used for care coordination and outreach."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "priority_group": {
                                "type": "integer",
                                "description": "VA priority group 1–8 (1 is highest), default 1",
                            },
                            "months_overdue": {
                                "type": "integer",
                                "description": "Months since last visit threshold, default 6",
                            },
                            "limit": {"type": "integer", "description": "Max results, default 50, max 200"},
                        },
                        "required": [],
                    }
                },
            }
        },
        "endpoint_template": "/tools/find_high_priority_veterans_overdue",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "check_presumptive_eligibility",
                "description": (
                    "Check whether a veteran's diagnoses qualify for presumptive "
                    "service connection based on their exposure history (e.g. Agent Orange, burn pits)."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "patient_id": {"type": "string", "description": "Patient UUID"},
                            "icd10_code": {
                                "type": "string",
                                "description": "Optional specific ICD-10 code to check, e.g. E11.9",
                            },
                        },
                        "required": ["patient_id"],
                    }
                },
            }
        },
        "endpoint_template": "/tools/check_presumptive_eligibility/{patient_id}",
        "path_params": ["patient_id"],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "get_sc_determination_queue",
                "description": "Get encounters pending service-connection determination review, with AI confidence scores.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "review_status": {
                                "type": "string",
                                "description": "One of: PENDING, APPROVED, REJECTED, NEEDS_CORRECTION; default PENDING",
                            },
                            "min_confidence": {
                                "type": "number",
                                "description": "Minimum AI confidence score 0.0–1.0, default 0.0",
                            },
                            "max_confidence": {
                                "type": "number",
                                "description": "Maximum AI confidence score 0.0–1.0, default 1.0",
                            },
                            "limit": {"type": "integer", "description": "Max results, default 50, max 200"},
                        },
                        "required": [],
                    }
                },
            }
        },
        "endpoint_template": "/tools/get_sc_determination_queue",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "get_sc_clinical_reminders",
                "description": "Get overdue or due clinical reminders for service-connected condition follow-up care.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "status": {
                                "type": "string",
                                "description": "One of: DUE, OVERDUE, COMPLETED, DEFERRED; default OVERDUE",
                            },
                            "sc_related_only": {
                                "type": "boolean",
                                "description": "Only show SC-related reminders, default true",
                            },
                            "limit": {"type": "integer", "description": "Max results, default 100, max 200"},
                        },
                        "required": [],
                    }
                },
            }
        },
        "endpoint_template": "/tools/get_sc_clinical_reminders",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "search_veterans_by_condition_exposure",
                "description": (
                    "Find veterans with both a specific diagnosis category AND a specific exposure type. "
                    "Useful for PACT Act outreach, e.g. burn pit veterans with respiratory conditions."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "exposure_type": {
                                "type": "string",
                                "description": (
                                    "One of: TOXIC_AIRBORNE_HAZARDS, AGENT_ORANGE, CAMP_LEJEUNE, "
                                    "IONIZING_RADIATION, COMBAT_VETERAN, POW, MST"
                                ),
                            },
                            "icd10_prefix": {
                                "type": "string",
                                "description": (
                                    "ICD-10 code prefix to filter diagnoses, e.g. 'J' for respiratory, "
                                    "'C' for cancer, 'E11' for type 2 diabetes"
                                ),
                            },
                            "active_diagnosis_only": {
                                "type": "boolean",
                                "description": "Only include active/chronic diagnoses, default true",
                            },
                            "limit": {"type": "integer", "description": "Max results, default 100, max 200"},
                        },
                        "required": ["exposure_type", "icd10_prefix"],
                    }
                },
            }
        },
        "endpoint_template": "/tools/search_veterans_by_condition_exposure",
        "path_params": [],
    },
    {
        "spec": {
            "toolSpec": {
                "name": "get_veteran_military_summary",
                "description": (
                    "Get complete military service history for a veteran: "
                    "service periods, toxic exposures, and VA eligibility summary."
                ),
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "patient_id": {"type": "string", "description": "Patient UUID"},
                        },
                        "required": ["patient_id"],
                    }
                },
            }
        },
        "endpoint_template": "/tools/get_veteran_military_summary/{patient_id}",
        "path_params": ["patient_id"],
    },
]


# ── MCPService ────────────────────────────────────────────────────────────────


class MCPService:
    """HTTP client for the MCP server's tool endpoints.

    Provides a Bedrock-compatible tool registry (tool_definitions) and a
    call_tool() method that dispatches requests to the correct MCP endpoint,
    handling both query-parameter and path-parameter tools transparently.
    """

    def __init__(
        self,
        base_url: str,
        client: httpx.AsyncClient | None = None,
        obs_config: ObservabilityConfig | None = None,
    ) -> None:
        self._owns_client = client is None
        self._http = client or httpx.AsyncClient(base_url=base_url, timeout=30.0)
        self._obs_config = obs_config

    @property
    def tool_definitions(self) -> list[dict]:
        """Return Bedrock toolSpec dicts for all registered MCP tools."""
        return [copy.deepcopy(entry["spec"]) for entry in _TOOL_REGISTRY]

    async def call_tool(self, name: str, tool_input: dict, user_id: str | None = None) -> dict:
        """Call a named MCP tool and return its JSON response.

        Args:
            name: Tool name matching a ``toolSpec.name`` in the registry.
            tool_input: Dict of input parameters from Claude's tool_use block.
            user_id: Authenticated user ID for PHI audit attribution.

        Returns:
            Parsed JSON response dict from the MCP server.

        Raises:
            MCPServiceError: If the tool name is unknown, the HTTP request fails,
                             or the server returns a non-2xx status code.
        """
        entry = next(
            (e for e in _TOOL_REGISTRY if e["spec"]["toolSpec"]["name"] == name),
            None,
        )
        if entry is None:
            raise MCPServiceError(f"Unknown tool: {name!r}")

        url = entry["endpoint_template"]
        for key in entry["path_params"]:
            if key not in tool_input:
                raise MCPServiceError(
                    f"Tool {name!r} requires path parameter {key!r} but it was not provided"
                )
            url = url.replace(f"{{{key}}}", quote(str(tool_input[key]), safe=""))

        query_params = {k: v for k, v in tool_input.items() if k not in entry["path_params"]}
        headers = {}
        if user_id:
            headers["X-User-Id"] = user_id
        stage_name = "mcp.call_tool"
        call_start = stage_timer_start()

        try:
            response = await self._http.get(url, params=query_params, headers=headers)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            duration_ms = stage_timer_elapsed_ms(call_start)
            emit_event(
                "orchestrator.mcp.call_tool.completed",
                fields={
                    "stage": stage_name,
                    "status": "error",
                    "duration_ms": round(duration_ms, 3),
                    "tool_name": name,
                    "error_class": "MCPServiceError",
                    "http_status": exc.response.status_code,
                },
                level="error",
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.mcp.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={
                    "stage": stage_name,
                    "status": "error",
                    "tool_name": name,
                    "error_class": "MCPServiceError",
                },
                fields={"http_status": exc.response.status_code},
                config=self._obs_config,
            )
            raise MCPServiceError(
                f"MCP tool {name!r} returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            duration_ms = stage_timer_elapsed_ms(call_start)
            emit_event(
                "orchestrator.mcp.call_tool.completed",
                fields={
                    "stage": stage_name,
                    "status": "error",
                    "duration_ms": round(duration_ms, 3),
                    "tool_name": name,
                    "error_class": "MCPServiceError",
                    "error_kind": type(exc).__name__,
                },
                level="error",
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.mcp.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={
                    "stage": stage_name,
                    "status": "error",
                    "tool_name": name,
                    "error_class": "MCPServiceError",
                },
                fields={"error_kind": type(exc).__name__},
                config=self._obs_config,
            )
            raise MCPServiceError(f"MCP connection error for tool {name!r}: {exc}") from exc
        try:
            result = response.json()
        except ValueError as exc:
            duration_ms = stage_timer_elapsed_ms(call_start)
            emit_event(
                "orchestrator.mcp.call_tool.completed",
                fields={
                    "stage": stage_name,
                    "status": "error",
                    "duration_ms": round(duration_ms, 3),
                    "tool_name": name,
                    "error_class": "MCPServiceError",
                    "error_kind": "InvalidJSON",
                },
                level="error",
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.mcp.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={
                    "stage": stage_name,
                    "status": "error",
                    "tool_name": name,
                    "error_class": "MCPServiceError",
                },
                fields={"error_kind": "InvalidJSON"},
                config=self._obs_config,
            )
            raise MCPServiceError(f"MCP tool {name!r} returned invalid JSON") from exc

        if isinstance(result, list):
            record_count = len(result)
        elif isinstance(result, dict):
            # Top-level dict payloads represent a single response envelope.
            record_count = 1
        else:
            record_count = 0

        duration_ms = stage_timer_elapsed_ms(call_start)
        emit_event(
            "orchestrator.mcp.call_tool.completed",
            fields={
                "stage": stage_name,
                "status": "success",
                "duration_ms": round(duration_ms, 3),
                "tool_name": name,
                "record_count": record_count,
            },
            config=self._obs_config,
        )
        emit_metric(
            "orchestrator.mcp.duration_ms",
            duration_ms,
            unit="Milliseconds",
            dimensions={
                "stage": stage_name,
                "status": "success",
                "tool_name": name,
            },
            fields={"record_count": record_count},
            config=self._obs_config,
        )

        return result

    async def close(self) -> None:
        """Close the underlying HTTP client (only if created internally)."""
        if self._owns_client:
            await self._http.aclose()
