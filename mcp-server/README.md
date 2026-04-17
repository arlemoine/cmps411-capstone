# MCP Server

## General

The MCP Server provides safe, scoped database query tools for the LLM. It connects to a PostgreSQL database (local container for dev, RDS for production) and exposes pre-defined functions (MCP tools) that the LLM Orchestrator can call.

**Key responsibilities:**
- Host MCP tools for querying patient data
- Validate inputs and sanitize queries
- Return structured JSON responses
- Enforce read-only access (no destructive operations)
- Log all PHI access for HIPAA compliance

**Tech stack:** Python, FastAPI, Fast-MCP SDK, SQLAlchemy, boto3, PostgreSQL

## Setup & Development

For general project setup, including Docker and running services, refer to the [main setup guide](../../docs/setup.md).

### Environment Variables

The MCP Server requires the `DATABASE_URL` environment variable, typically set in a `.env` file in the `infra/docker/` directory:

```
DATABASE_URL=postgresql://dev:devpass@database:5432/patient_data
```
*(For production, this is managed via AWS Secrets Manager.)*

### Project Structure

```
mcp-server/
├── main.py                 # FastAPI entry point
├── requirements.txt        # Dependencies
├── core/                   # Core infrastructure (db_utils, secrets, auth, audit)
├── tools/                  # MCP tool implementations (each tool in its own subdirectory)
└── tests/
```

### MCP Tool Design Principles

MCP tools are designed for safety and predictability:
-   **Specific inputs**: No arbitrary SQL. Tools accept well-defined parameters.
-   **Read-only operations**: Tools are restricted to data retrieval; no destructive operations.
-   **Structured outputs**: Return predictable JSON formats.
-   **Input validation**: Built-in validation to prevent invalid queries.
-   **Safety boundary**: They provide a critical layer between AI and the database.

### Creating a New MCP Tool

1.  **Create tool directory**: `tools/your_tool_name/` with `__init__.py`, `tool.py`, and `meta.yaml`.
2.  **Implement in `tool.py`**: Define your FastAPI router with specific inputs and structured JSON outputs.
3.  **Define metadata in `meta.yaml`**: Provide the tool's `name`, `description`, and `required_roles`.
4.  **Register in `main.py`**: Include your tool's router in the main FastAPI application.

Refer to existing tools in `mcp-server/tools/` for examples.

## Testing

Tests are run using `pytest` inside the Docker container.
```bash
docker exec capstone-mcp-server python -m pytest --tb=short -q
```
You can also manually test tools using `curl` or Postman against `http://localhost:8000/tools/your_tool_name`.
