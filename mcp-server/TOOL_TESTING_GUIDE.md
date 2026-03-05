# MCP Tool Testing Guide

## Quick Start

```bash
# Start the MCP server
cd /home/olise/Projects/spring_2026_capstone/mcp-server
python main.py
```

Server will run at: `http://localhost:8000`

## Available Tools (8 VA-Specific Tools)

### 1. Search Veterans by Exposure
**Endpoint:** `GET /tools/search_veterans_by_exposure`

**Use Case:** Find veterans with specific exposures (Agent Orange, burn pits, Camp Lejeune)

**Example:**
```bash
curl "http://localhost:8000/tools/search_veterans_by_exposure?exposure_type=AGENT_ORANGE&verified_only=false&limit=10"
```

**Demo Query:** "Show me all veterans with Agent Orange exposure"

---

### 2. Get Patient SC Disabilities
**Endpoint:** `GET /tools/get_patient_sc_disabilities/{patient_id}`

**Use Case:** Get all service-connected disabilities with ratings

**Example:**
```bash
curl "http://localhost:8000/tools/get_patient_sc_disabilities/{patient_id}"
```

**Demo Query:** "What are this veteran's service-connected disabilities and ratings?"

---

### 3. Find High-Priority Veterans Overdue
**Endpoint:** `GET /tools/find_high_priority_veterans_overdue`

**Use Case:** Quality of care - identify veterans overdue for visits

**Example:**
```bash
curl "http://localhost:8000/tools/find_high_priority_veterans_overdue?priority_group=1&months_overdue=6&limit=20"
```

**Demo Query:** "Which Priority Group 1 veterans haven't been seen in 6 months?"

---

### 4. Check Presumptive Eligibility
**Endpoint:** `GET /tools/check_presumptive_eligibility/{patient_id}`

**Use Case:** AI-driven eligibility checking for presumptive conditions

**Example:**
```bash
curl "http://localhost:8000/tools/check_presumptive_eligibility/{patient_id}"
```

**Demo Query:** "Does this veteran's diabetes qualify for Agent Orange presumptive service connection?"

---

### 5. Get SC Determination Queue
**Endpoint:** `GET /tools/get_sc_determination_queue`

**Use Case:** Workflow automation - encounters needing provider review

**Example:**
```bash
curl "http://localhost:8000/tools/get_sc_determination_queue?review_status=PENDING&min_confidence=0.0&max_confidence=0.8&limit=20"
```

**Demo Query:** "Show me low-confidence AI recommendations that need provider review"

---

### 6. Get SC Clinical Reminders
**Endpoint:** `GET /tools/get_sc_clinical_reminders`

**Use Case:** Follow-up care for service-connected conditions

**Example:**
```bash
curl "http://localhost:8000/tools/get_sc_clinical_reminders?status=OVERDUE&sc_related_only=true&limit=50"
```

**Demo Query:** "Which veterans have overdue follow-ups for their service-connected conditions?"

---

### 7. Search Veterans by Condition and Exposure
**Endpoint:** `GET /tools/search_veterans_by_condition_exposure`

**Use Case:** PACT Act outreach - find veterans with both exposure AND diagnosis

**Example:**
```bash
# Burn pit veterans with respiratory conditions (ICD-10 starts with J)
curl "http://localhost:8000/tools/search_veterans_by_condition_exposure?exposure_type=TOXIC_AIRBORNE_HAZARDS&icd10_prefix=J&active_diagnosis_only=true&limit=50"
```

**Demo Query:** "Find all burn pit veterans with respiratory conditions for PACT Act outreach"

---

### 8. Get Veteran Military Summary
**Endpoint:** `GET /tools/get_veteran_military_summary/{patient_id}`

**Use Case:** Benefits coordination - complete military history in one view

**Example:**
```bash
curl "http://localhost:8000/tools/get_veteran_military_summary/{patient_id}"
```

**Demo Query:** "Show me this veteran's complete military service history and exposures"

---

## Testing from Browser (Interactive API Docs)

Navigate to: `http://localhost:8000/docs`

FastAPI provides automatic interactive documentation where you can:
1. See all available endpoints
2. Click "Try it out" on any tool
3. Fill in parameters
4. Execute requests
5. See responses

---

## Tool Metadata Endpoint

Get metadata for all tools (for frontend rendering):

```bash
curl "http://localhost:8000/tools/metadata"
```

This returns all tool descriptions, categories, and use cases from their `meta.yaml` files.

---

## Health Checks

```bash
# Health check
curl "http://localhost:8000/health"

# Connection pool metrics
curl "http://localhost:8000/metrics"
```

---

## Pitch Talking Points

### VA-Specific Innovation
- **8 specialized tools** for VA healthcare workflows
- Built on **real VA data schema** (service-connected disabilities, exposures, presumptive conditions)
- Addresses **PACT Act outreach** (burn pit veterans)

### AI-Powered Decision Support
- **Presumptive eligibility checking** - AI suggests service connection claims
- **Service connection determination queue** - AI recommends SC-related encounters
- **Confidence scoring** - Low-confidence cases flagged for human review

### Quality of Care
- **Proactive outreach** - Find high-priority veterans overdue for care
- **SC-related reminders** - Ensure follow-up for service-connected conditions
- **Population health** - Identify cohorts for targeted interventions

### Safe Data Access
- **No arbitrary SQL** - Pre-defined, scoped tools only
- **HIPAA audit logging** - Every data access tracked
- **SQL injection prevention** - ORM-based queries
- **Type validation** - Pydantic models ensure data integrity

---

## Sample Patient IDs

To test tools that require patient_id, first call:

```bash
# Get a list of patients
curl "http://localhost:8000/tools/get_patients_by_age?min_age=0&max_age=100&limit=5"
```

Copy a patient ID from the response and use it in other tools.

---

## Frontend Integration

If you have a Chat UI, it should call these tools via the LLM Orchestrator, which will:
1. Parse user questions
2. Determine which tool to call
3. Format tool parameters
4. Execute tool via MCP Server
5. Return results to user in natural language

Example flow:
```
User: "Show me burn pit veterans with asthma"
  ↓
LLM Orchestrator determines this needs: search_veterans_by_condition_exposure
  ↓
Calls: /tools/search_veterans_by_condition_exposure?exposure_type=TOXIC_AIRBORNE_HAZARDS&icd10_prefix=J45
  ↓
MCP Server returns structured JSON
  ↓
LLM formats response: "Found 23 veterans with burn pit exposure and asthma diagnoses..."
```
