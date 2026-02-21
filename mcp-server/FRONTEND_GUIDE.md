# Frontend Access Guide

## 🌐 How to Access the Frontend

### Step 1: Start the MCP Server

```bash
cd /home/olise/Projects/spring_2026_capstone/mcp-server
python main.py
```

You should see:
```
🚀 MCP Server starting in development mode...
✅ Database connection pool initialized
✅ Database connection test successful
INFO:     Uvicorn running on http://0.0.0.0:8000
```

### Step 2: Open Your Browser

Navigate to: **http://localhost:8000**

---

## 🎨 What You'll See

### Header
- Title: "MCP Server - Healthcare Tool Testing"
- Connection status indicator

### Tool Cards (10 total)
The frontend automatically loads all tools from their `meta.yaml` files:

1. **get_patients_by_age** - Filter patients by age, gender, state
2. **get_patient_full_info** - Get complete patient information
3. **search_veterans_by_exposure** - Find veterans by exposure type
4. **get_patient_sc_disabilities** - Get service-connected disabilities
5. **find_high_priority_veterans_overdue** - Find overdue high-priority vets
6. **check_presumptive_eligibility** - Check presumptive condition eligibility
7. **get_sc_determination_queue** - Get SC determination review queue
8. **search_veterans_by_condition_exposure** - Find vets by condition + exposure
9. **get_sc_clinical_reminders** - Get overdue SC reminders
10. **get_veteran_military_summary** - Get complete military history

Each card shows:
- Tool description
- Form inputs (automatically generated from meta.yaml)
- Submit button

### Results Panel
- Shows JSON results or formatted patient cards
- Clickable patient cards auto-fill patient_id in other forms

---

## 🎯 Demo Workflow for Your Pitch

### Workflow 1: Find Patients and Get Details

1. **Get a list of patients:**
   - Scroll to "get_patients_by_age" card
   - Leave defaults (min_age: 0, max_age: 150)
   - Click "Submit"
   - Results show as clickable patient cards

2. **Click any patient card:**
   - Patient ID automatically copied to all patient_id input fields
   - Status message confirms: "Patient ID copied to form!"

3. **Get full patient info:**
   - Scroll to "get_patient_full_info" card
   - patient_id is already filled in
   - Click "Submit"
   - See demographics, medications, labs, diagnoses, vitals

4. **Check veteran status:**
   - Scroll to "get_veteran_military_summary" card
   - patient_id is already filled in
   - Click "Submit"
   - See military service, exposures, VA eligibility

---

### Workflow 2: VA-Specific Queries

1. **Find Agent Orange Veterans:**
   - Scroll to "search_veterans_by_exposure"
   - Select: exposure_type = "AGENT_ORANGE"
   - Click "Submit"
   - See list of veterans with Agent Orange exposure

2. **Check Presumptive Eligibility:**
   - Click any veteran from above
   - Scroll to "check_presumptive_eligibility"
   - Click "Submit"
   - See matched presumptive conditions

3. **Find PACT Act Candidates:**
   - Scroll to "search_veterans_by_condition_exposure"
   - Select: exposure_type = "TOXIC_AIRBORNE_HAZARDS"
   - Enter: icd10_prefix = "J" (respiratory)
   - Click "Submit"
   - See burn pit veterans with respiratory conditions

---

### Workflow 3: Quality of Care

1. **Find Overdue High-Priority Veterans:**
   - Scroll to "find_high_priority_veterans_overdue"
   - Set: priority_group = 1
   - Set: months_overdue = 6
   - Click "Submit"
   - See Priority Group 1 veterans needing outreach

2. **Check SC Reminders:**
   - Scroll to "get_sc_clinical_reminders"
   - Select: status = "OVERDUE"
   - Click "Submit"
   - See overdue service-connected follow-ups

3. **Review SC Determination Queue:**
   - Scroll to "get_sc_determination_queue"
   - Select: review_status = "PENDING"
   - Set: max_confidence = 0.8
   - Click "Submit"
   - See low-confidence cases needing provider review

---

## 🔧 Frontend Features

### Automatic Form Generation
- Frontend reads `input_schema` from meta.yaml
- Generates appropriate inputs:
  - **Dropdowns** for fields with `options`
  - **Number inputs** for integer/number types
  - **Text inputs** for strings
  - **Default values** pre-filled

### Smart Patient Selection
- Patient list results show as cards
- Clicking a card auto-fills all patient_id fields
- No copy-paste needed!

### Real-Time Status
- Success messages (green)
- Error messages (red)
- Result counts displayed

### Interactive Results
- JSON formatting with syntax highlighting
- Scrollable results panel
- Copy-paste friendly

---

## 🐛 Troubleshooting

### "Cannot connect to MCP Server"
**Problem:** Frontend can't reach backend

**Solution:**
```bash
# Check if server is running
curl http://localhost:8000/health

# If not, start it
python main.py
```

### "Failed to load tools"
**Problem:** `/tools/metadata` endpoint error

**Solution:**
- Check that all meta.yaml files exist
- Ensure proper YAML syntax
- Restart the server

### "Database is disconnected"
**Problem:** Can't connect to PostgreSQL

**Solution:**
```bash
# Check Docker
docker ps | grep postgres

# Check connection string in .env
cat .env | grep DATABASE_URL
```

### Empty Results
**Problem:** Query returns no data

**Possible reasons:**
- Database is empty (no test data loaded)
- Filters too restrictive (try broader search)
- Patient ID doesn't exist (get valid ID from get_patients_by_age first)

---

## 📱 Alternative Access Methods

### 1. Interactive API Docs (Swagger)
URL: http://localhost:8000/docs

Features:
- See all endpoints
- Try requests directly
- See request/response schemas
- Download OpenAPI spec

### 2. Command Line (curl)
```bash
# Example: Get patients
curl "http://localhost:8000/tools/get_patients_by_age?min_age=0&max_age=100&limit=10"
```

### 3. Automated Test Script
```bash
./test_tools.sh
```

---

## 🎬 Pitch Demo Tips

### Before You Start
1. Have server running
2. Have browser open to http://localhost:8000
3. Have database populated with test data
4. Test one workflow end-to-end

### During Demo
1. **Start simple:** Get list of patients
2. **Show clickability:** Click patient card, show auto-fill
3. **Show VA tools:** Search by exposure, check presumptive eligibility
4. **Show quality tools:** Find overdue veterans
5. **Show workflow tools:** SC determination queue
6. **Highlight automatic form generation:** "No manual API calls needed"

### Key Talking Points
- "Forms auto-generate from metadata"
- "Click any patient to auto-fill other forms"
- "All 10 tools available in one interface"
- "Real-time validation and error handling"
- "Same tools used by LLM Orchestrator in Chat UI"

---

## 🚀 Next Steps

### For Production
- Add authentication (JWT tokens)
- Add role-based access control
- Add audit log viewer
- Add export functionality (CSV, PDF)
- Add search/filter within results

### For Demo Enhancement
- Add loading spinners
- Add result highlighting
- Add favorite tools
- Add recent queries history
- Add keyboard shortcuts

---

## 📞 Quick Reference

- **Frontend URL:** http://localhost:8000
- **API Docs:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health
- **Tool Metadata:** http://localhost:8000/tools/metadata
- **Metrics:** http://localhost:8000/metrics
