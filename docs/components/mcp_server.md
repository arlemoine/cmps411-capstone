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

## Setup

1. **Navigate to component**
   ```bash
   cd mcp-server
   ```

2. **Create .env file**
   ```bash
   cp .env.example .env
   ```

   For local development:
   ```bash
   DATABASE_URL=postgresql://dev:devpass@database:5432/healthcare
   ```

3. **Start via Docker** (from infra/docker/)
   ```bash
   docker compose up mcp-server database
   ```

4. **Verify server is running**
   ```bash
   curl http://localhost:8000/health
   ```

## Development

### Project Structure
```
mcp-server/
├── main.py                 # FastAPI entry point
├── requirements.txt        # Dependencies (coordinate changes with Infra)
├── core/                   # Infrastructure
│   ├── db_utils.py        # Database connection pooling
│   ├── secrets.py         # AWS Secrets Manager integration
│   ├── auth.py            # JWT authentication
│   └── audit.py           # HIPAA audit logging
├── tools/                  # MCP tool implementations
│   ├── ehr_patients/      # Example: patient search
│   │   ├── tool.py
│   │   └── meta.yaml
│   └── icd10_lookup/
└── tests/
```

### Creating a New MCP Tool

1. **Create tool directory**
   ```bash
   mkdir tools/your_tool_name
   cd tools/your_tool_name
   touch __init__.py tool.py meta.yaml
   ```

2. **Implement in tool.py** (FastAPI router)
   ```python
   from fastapi import APIRouter, Depends
   from pydantic import BaseModel

   router = APIRouter()

   class RequestModel(BaseModel):
       patient_id: int

   @router.post("/your_tool_name")
   async def your_tool(request: RequestModel):
       # Validate inputs
       # Query database using SQLAlchemy
       # Return structured JSON
       return {"result": "data"}
   ```

3. **Define metadata in meta.yaml**
   ```yaml
   name: your_tool_name
   description: What this tool does
   required_roles: [clinician]
   ```

4. **Register in main.py**
   ```python
   from tools.your_tool_name.tool import router
   app.include_router(router, prefix="/tools")
   ```

5. **Test**
   ```bash
   pytest tests/test_tools.py -v
   ```

### MCP Tool Design Principles

**Specific inputs** - No arbitrary SQL
```python
# Good
def get_patient_meds(patient_id: int):
    pass

# Bad - never allow arbitrary SQL
def execute_query(sql: str):
    pass
```

**Read-only operations**
```python
# Good
db.query(Medication).filter_by(patient_id=id).all()

# Bad - no destructive operations
db.delete(patient)
```

**Structured outputs**
```python
# Good - predictable format
return {"medications": [{"name": "Aspirin", "dosage": "100mg"}]}

# Bad - raw database rows
return db.execute(sql).fetchall()
```

**Input validation**
```python
if patient_id <= 0:
    raise ValueError("Invalid patient_id")
```

### Testing Tools

```bash
# Run all tests
pytest

# Run specific test
pytest tests/test_tools.py::test_patient_search

# With coverage
pytest --cov=. --cov-report=html
```

### Planned MCP Tools

- [ ] `ehr_patients` - Patient search and demographics
- [ ] `icd10_lookup` - Diagnosis code lookup
- [ ] `patient_medications` - Medication history
- [ ] `patient_labs` - Lab results
- [ ] `patient_encounters` - Visit history
- [ ] `overdue_checkups` - Patients needing care
- [ ] `medication_conflicts` - Drug interaction checking
- [ ] `aggregate_stats` - Population health analytics

## Q&A

**Q: How do I add a new Python dependency?**
A: Add to requirements.txt and notify Infra lead. They will rebuild the container for the team.

**Q: Database connection fails - what do I check?**
A:
1. Verify DATABASE_URL in .env matches database container settings
2. Check database container is running: `docker compose ps database`
3. Check database logs: `docker compose logs database`
4. Try restarting both services: `docker compose restart database mcp-server`

**Q: How do I test a tool without the full system?**
A: Use curl or Postman to call endpoints directly:
```bash
curl -X POST http://localhost:8000/tools/ehr_patients/search \
  -H "Content-Type: application/json" \
  -d '{"last_name": "Smith"}'
```

**Q: What's the difference between MCP tools and regular API endpoints?**
A: MCP tools have standardized schemas (meta.yaml) that the LLM Orchestrator reads to understand what parameters each tool accepts. This allows the AI to call tools dynamically.

**Q: Do I need to worry about SQL injection?**
A: No, if you use SQLAlchemy ORM correctly. Never concatenate user input into SQL strings - always use parameterized queries via the ORM.

**Q: Where do logs go?**
A: Local: stdout/stderr (view with `docker compose logs mcp-server`)
Production: AWS CloudWatch (configured by Infra lead)
