8 of many
Capstone Course Database Expansion
External
Inbox
Josh M. Thomas <jthomas@dssinc.com>
	
AttachmentsTue, Feb 3, 10:20 AM
	
	
to Adriean, Adam, Eric, paul.stumpf@selu.edu, me, hunter.fernandez@selu.edu, Sara, Andres, Raul
Hey guys,

We decided to give you more tables in RDS so that you have the option of making more complicated and useful queries with your MCP tool calls.

The VA_Database_Schema_Reference.md file has sample queries you could run against the database for these new tables.

The full schema is in schema.sql

Josh Thomas | Enterprise AI Architect

PHONE:  816.522.2133
EMAIL:   jthomas@dssinc.com

 

701 US HIGHWAY 1, SUITE 101, NORTH PALM BEACH, FLORIDA 33408

FC_RGB

          email_sig-twitter     email_sig-linkedin     email_sig-blog

PRIVILEGE AND CONFIDENTIALITY NOTICE:  The contents of this e-mail transmission, and any documents, files or previous e-mail messages attached to it are intended solely for the party or parties addressed; and may contain proprietary or private communication that is legally privileged and may constitute inside or non-public information under international, federal or state securities laws.  If you are not the intended recipient of this e-mail message or if this e-mail message has been addressed to you in error, any review, use, dissemination, distribution, saving or copying of this e-mail is STRICTLY PROHIBITED.  Do not disclose the contents or take any action in reliance upon the information contained in this e-mail transmission.  Please notify the sender immediately of the error by return e-mail and/or phone and please delete this message from your system.  You may call DSS, Inc.’s corporate office in Juno Beach, Florida, U.S.A. at (+1) (561) 284-7000 if you need additional assistance.  Thank you in advance for your cooperation.

 



...

[Message clipped]  View entire message
 2 Attachments
  •  Scanned by Gmail

# VA Service-Connected Care Database Schema Reference

This document describes the VA-specific tables added to the clinical database for Service-Connected Condition Eligibility (SCCE) workflows.

## Overview

The database now includes tables to support VA healthcare scenarios including:
- Military service history tracking
- VBA-rated disability management
- Special authority eligibilities (Agent Orange, Camp Lejeune, burn pits)
- Per-encounter "care related to" determinations
- Presumptive condition reference data

## Database Connection

**Host:** `capstone-dev-cluster.cluster-cg5ksmgumu7w.us-east-1.rds.amazonaws.com`
**Database:** `clinical_db`
**Port:** `5432`
**Read-only User:** `mcp_readonly`

> **Note:** The database is in a private subnet. To execute queries programmatically, use the **AWS RDS Data API** instead of direct connections. See the "Using RDS Data API" section below.

---

## New Tables

### 1. `vba_disability_codes` (Reference Table)

Lookup table of VBA disability rating codes.

| Column | Type | Description |
|--------|------|-------------|
| `code` | VARCHAR(10) | VBA code (e.g., '9411' for PTSD) - Primary Key |
| `description` | TEXT | Condition description |
| `category` | VARCHAR(100) | Category (Mental Health, Cardiovascular, etc.) |
| `body_system` | VARCHAR(100) | Body system affected |
| `icd10_mappings` | TEXT[] | Related ICD-10 codes |

**Sample Data:**
| Code | Description | Category |
|------|-------------|----------|
| 9411 | Post-Traumatic Stress Disorder (PTSD) | Mental Health |
| 7913 | Diabetes Mellitus Type II | Endocrine |
| 7101 | Hypertensive Vascular Disease | Cardiovascular |
| 6100 | Hearing Loss, Bilateral | Sensory |
| 6260 | Tinnitus | Sensory |
| 5237 | Lumbosacral Strain | Musculoskeletal |

---

### 2. `military_service`

Tracks military service periods for veteran patients.

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `patient_id` | UUID | Foreign key to patients |
| `branch` | VARCHAR(50) | ARMY, NAVY, AIR_FORCE, MARINE_CORPS, COAST_GUARD, etc. |
| `service_start_date` | DATE | Service begin date |
| `service_end_date` | DATE | Service end date |
| `service_type` | VARCHAR(50) | ACTIVE_DUTY, RESERVE, NATIONAL_GUARD |
| `discharge_type` | VARCHAR(50) | HONORABLE, GENERAL, etc. |
| `primary_unit` | VARCHAR(200) | Unit name (e.g., "1st Infantry Division") |
| `theater` | VARCHAR(100) | Theater of service (Vietnam, Iraq, Afghanistan, etc.) |
| `combat_exposure` | BOOLEAN | Whether veteran had combat exposure |
| `verified` | BOOLEAN | Whether service has been verified |

---

### 3. `rated_disabilities`

Tracks VBA-rated service-connected disabilities for each patient.

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `patient_id` | UUID | Foreign key to patients |
| `vba_code` | VARCHAR(10) | Foreign key to vba_disability_codes |
| `description` | TEXT | Condition description |
| `rating_percentage` | INTEGER | Rating percentage (0-100) |
| `effective_date` | DATE | Rating effective date |
| `connection_type` | VARCHAR(50) | DIRECT, SECONDARY, PRESUMPTIVE, AGGRAVATION |
| `secondary_to_id` | UUID | For secondary conditions, links to primary |
| `presumptive_basis` | VARCHAR(100) | e.g., "Agent Orange" |
| `status` | VARCHAR(20) | ACTIVE, STATIC, REEVALUATION_PENDING |

---

### 4. `special_authorities`

Tracks special authority eligibilities.

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `patient_id` | UUID | Foreign key to patients |
| `authority_type` | VARCHAR(50) | Type of special authority (see below) |
| `verified` | BOOLEAN | Whether eligibility is verified |
| `exposure_location` | VARCHAR(200) | Location of exposure |
| `exposure_start_date` | DATE | Exposure start date |
| `exposure_end_date` | DATE | Exposure end date |
| `registry_exam_date` | DATE | Registry exam date (if applicable) |
| `status` | VARCHAR(20) | ACTIVE, PENDING_VERIFICATION, INACTIVE |

**Authority Types:**
- `AGENT_ORANGE` - Vietnam era herbicide exposure
- `IONIZING_RADIATION` - Nuclear testing exposure
- `SHAD` - Shipboard Hazard and Defense
- `CAMP_LEJEUNE` - Camp Lejeune water contamination
- `TOXIC_AIRBORNE_HAZARDS` - PACT Act burn pit exposure
- `COMBAT_VETERAN` - Combat zone service
- `PURPLE_HEART` - Purple Heart recipient
- `POW` - Prisoner of War
- `MST` - Military Sexual Trauma

---

### 5. `va_eligibility`

Tracks VA enrollment and eligibility status.

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `patient_id` | UUID | Foreign key to patients (unique) |
| `primary_eligibility` | VARCHAR(100) | e.g., "SC 70% or Greater" |
| `enrollment_date` | DATE | VA enrollment date |
| `priority_group` | INTEGER | Priority group 1-8 |
| `enrollment_status` | VARCHAR(50) | ENROLLED, PENDING, REJECTED, CANCELLED |
| `combined_sc_percentage` | INTEGER | Combined service-connected rating (0-100) |
| `means_test_status` | VARCHAR(50) | Means test status |
| `icn` | VARCHAR(50) | Integration Control Number |

---

### 6. `service_connection_determinations`

Tracks "care related to" responses for each encounter.

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `encounter_id` | UUID | Foreign key to encounters (unique) |
| `patient_id` | UUID | Foreign key to patients |
| `related_to_sc_disability` | BOOLEAN | Care related to SC disability? |
| `related_to_agent_orange` | BOOLEAN | Care related to Agent Orange? |
| `related_to_ionizing_radiation` | BOOLEAN | Care related to radiation? |
| `related_to_shad` | BOOLEAN | Care related to SHAD? |
| `related_to_camp_lejeune` | BOOLEAN | Care related to Camp Lejeune? |
| `related_to_toxic_airborne_hazards` | BOOLEAN | Care related to burn pits? |
| `ai_recommended_sc_related` | BOOLEAN | AI recommendation |
| `ai_confidence_score` | DECIMAL(5,4) | AI confidence (0.0000 - 1.0000) |
| `review_status` | VARCHAR(50) | PENDING, APPROVED, REJECTED, NEEDS_CORRECTION |
| `documenting_provider` | VARCHAR(100) | Provider who made determination |

---

### 7. `presumptive_conditions`

Reference table for conditions presumed service-connected by exposure type.

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `exposure_type` | VARCHAR(50) | AGENT_ORANGE, CAMP_LEJEUNE, TOXIC_AIRBORNE_HAZARDS, etc. |
| `condition_name` | VARCHAR(200) | Condition name |
| `icd10_codes` | TEXT[] | Related ICD-10 codes |
| `cfr_citation` | VARCHAR(100) | CFR citation (e.g., "38 CFR 3.309(e)") |
| `service_location` | TEXT | Required service location |
| `service_date_start` | DATE | Required service date range start |
| `service_date_end` | DATE | Required service date range end |
| `minimum_service_days` | INTEGER | Minimum service days required |

---

### 8. `clinical_reminders`

Tracks clinical reminders including SC-related follow-ups.

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `patient_id` | UUID | Foreign key to patients |
| `reminder_name` | VARCHAR(200) | Reminder name |
| `reminder_type` | VARCHAR(50) | SCREENING, FOLLOW_UP, LAB_DUE, SC_FOLLOW_UP, etc. |
| `sc_related` | BOOLEAN | Is this reminder SC-related? |
| `sc_disability_id` | UUID | Related SC disability |
| `due_date` | DATE | When reminder is due |
| `status` | VARCHAR(20) | DUE, OVERDUE, COMPLETED, DEFERRED |

---

## Modified Tables

### `medications` (Updated)

Added columns for service-connection tracking:

| Column | Type | Description |
|--------|------|-------------|
| `sc_related` | BOOLEAN | Is medication for SC condition? |
| `sc_disability_id` | UUID | Related SC disability |
| `sc_notes` | TEXT | SC-related notes |

---

## Sample Queries

### Find Vietnam Veterans with Agent Orange Exposure

```sql
SELECT
    p.first_name, p.last_name, p.mrn,
    ms.theater, ms.service_start_date, ms.service_end_date,
    sa.authority_type, sa.exposure_location
FROM patients p
JOIN military_service ms ON p.id = ms.patient_id
JOIN special_authorities sa ON p.id = sa.patient_id
WHERE ms.theater = 'Vietnam'
  AND sa.authority_type = 'AGENT_ORANGE'
ORDER BY p.last_name;
```

### Find Patients with Specific SC Disability

```sql
SELECT
    p.first_name, p.last_name, p.mrn,
    rd.vba_code, vdc.description, rd.rating_percentage,
    rd.connection_type, rd.effective_date
FROM patients p
JOIN rated_disabilities rd ON p.id = rd.patient_id
JOIN vba_disability_codes vdc ON rd.vba_code = vdc.code
WHERE rd.vba_code = '9411'  -- PTSD
  AND rd.status = 'ACTIVE'
ORDER BY rd.rating_percentage DESC;
```

### Find High-Priority Veterans Overdue for Visits

```sql
SELECT
    p.first_name, p.last_name, p.mrn,
    ve.combined_sc_percentage, ve.priority_group,
    MAX(e.encounter_date) as last_visit
FROM patients p
JOIN va_eligibility ve ON p.id = ve.patient_id
LEFT JOIN encounters e ON p.id = e.patient_id
WHERE ve.priority_group = 1
GROUP BY p.id, p.first_name, p.last_name, p.mrn,
         ve.combined_sc_percentage, ve.priority_group
HAVING MAX(e.encounter_date) < CURRENT_DATE - INTERVAL '6 months'
ORDER BY ve.combined_sc_percentage DESC;
```

### Check if a Diagnosis is Presumptive for an Exposure

```sql
SELECT
    pc.condition_name, pc.cfr_citation, pc.exposure_type,
    pc.service_location, pc.service_date_start, pc.service_date_end
FROM presumptive_conditions pc
WHERE 'E11.9' = ANY(pc.icd10_codes)  -- Type 2 Diabetes
  AND pc.exposure_type = 'AGENT_ORANGE';
```

### Find Encounters Pending SC Determination Review

```sql
SELECT
    p.first_name, p.last_name,
    e.encounter_date, e.chief_complaint,
    scd.related_to_sc_disability, scd.ai_confidence_score,
    scd.review_status, scd.documenting_provider
FROM service_connection_determinations scd
JOIN encounters e ON scd.encounter_id = e.id
JOIN patients p ON scd.patient_id = p.id
WHERE scd.review_status = 'PENDING'
  AND scd.ai_confidence_score < 0.80
ORDER BY scd.ai_confidence_score ASC
LIMIT 20;
```

### Find Burn Pit Veterans with Respiratory Conditions

```sql
SELECT
    p.first_name, p.last_name, p.mrn,
    sa.exposure_location,
    d.icd10_code, d.description as diagnosis
FROM patients p
JOIN special_authorities sa ON p.id = sa.patient_id
JOIN diagnoses d ON p.id = d.patient_id
WHERE sa.authority_type = 'TOXIC_AIRBORNE_HAZARDS'
  AND d.icd10_code LIKE 'J%'  -- Respiratory codes
  AND d.status IN ('active', 'chronic')
ORDER BY p.last_name;
```

### Get SC Determination Accuracy Dashboard

```sql
SELECT
    scd.documenting_provider,
    COUNT(*) as total_determinations,
    SUM(CASE WHEN review_status = 'APPROVED' THEN 1 ELSE 0 END) as approved,
    SUM(CASE WHEN review_status = 'REJECTED' THEN 1 ELSE 0 END) as rejected,
    ROUND(AVG(ai_confidence_score) * 100, 1) as avg_ai_confidence
FROM service_connection_determinations scd
GROUP BY scd.documenting_provider
ORDER BY total_determinations DESC;
```

### Find Overdue SC-Related Clinical Reminders

```sql
SELECT
    p.first_name, p.last_name, p.mrn,
    cr.reminder_name, cr.due_date, cr.status,
    CURRENT_DATE - cr.due_date as days_overdue
FROM clinical_reminders cr
JOIN patients p ON cr.patient_id = p.id
WHERE cr.sc_related = true
  AND cr.status = 'OVERDUE'
ORDER BY days_overdue DESC;
```

---

## Using RDS Data API

Since the RDS database is in a private subnet, use the AWS RDS Data API for programmatic access.

### Python Example

```python
import boto3

# Configuration
CLUSTER_ARN = "arn:aws:rds:us-east-1:387197481800:cluster:capstone-dev-cluster"
SECRET_ARN = "arn:aws:secretsmanager:us-east-1:387197481800:secret:capstone/dev/rds/mcp-readonly-JWSbPf"
DATABASE = "clinical_db"

# Create client (use 'capstone' profile)
session = boto3.Session(profile_name='capstone', region_name='us-east-1')
client = session.client('rds-data')

# Execute query
response = client.execute_statement(
    resourceArn=CLUSTER_ARN,
    secretArn=SECRET_ARN,
    database=DATABASE,
    sql="SELECT COUNT(*) FROM military_service"
)

# Process results
for record in response['records']:
    print(record)
```

### AWS CLI Example

```bash
aws rds-data execute-statement \
    --resource-arn "arn:aws:rds:us-east-1:387197481800:cluster:capstone-dev-cluster" \
    --secret-arn "arn:aws:secretsmanager:us-east-1:387197481800:secret:capstone/dev/rds/mcp-readonly-JWSbPf" \
    --database "clinical_db" \
    --sql "SELECT COUNT(*) FROM military_service" \
    --profile capstone \
    --region us-east-1
```

---

## Data Counts

| Table | Records |
|-------|---------|
| patients | 749 |
| military_service | 449 |
| rated_disabilities | 1,132 |
| special_authorities | 297 |
| va_eligibility | 449 |
| service_connection_determinations | 1,209 |
| clinical_reminders | 603 |
| presumptive_conditions | 29 |
| vba_disability_codes | 15 |

---

## Entity Relationships

```
patients (749)
    |
    +-- military_service (449) -- ~60% are veterans
    |
    +-- rated_disabilities (1,132) -- Multiple per patient
    |       |
    |       +-- vba_disability_codes (15) -- Reference table
    |
    +-- special_authorities (297)
    |
    +-- va_eligibility (449) -- 1:1 with veteran patients
    |
    +-- encounters (existing)
            |
            +-- service_connection_determinations (1,209)

presumptive_conditions (29) -- Reference table for all exposures
```

---

## Regulatory References

- **38 CFR 3.309(e)** - Agent Orange presumptive conditions
- **38 CFR 3.309(f)** - Camp Lejeune presumptive conditions
- **PACT Act** - Toxic airborne hazards/burn pit presumptive conditions
