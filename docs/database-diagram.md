# Database Schema Diagram

This document contains Entity-Relationship Diagrams (ERD) for the CMPS 411 Healthcare AI system databases.

## User Database (`user_data`)

```mermaid
erDiagram
    users ||--o{ user_identities : "has"
    users ||--o{ conversations : "creates"
    users ||--o{ bookmarks : "saves"
    users ||--o{ user_activity_log : "generates"
    conversations ||--o{ messages : "contains"
    conversations ||--o{ bookmarks : "bookmarked_in"
    
    users {
        uuid id PK
        varchar email UK
        varchar username
        varchar display_name
        varchar theme_preference
        timestamp created_at
        timestamp updated_at
        timestamp last_login_at
    }
    
    user_identities {
        uuid id PK
        uuid user_id FK
        varchar provider
        varchar provider_user_id
        jsonb provider_metadata
        timestamp created_at
        timestamp updated_at
    }
    
    conversations {
        uuid id PK
        uuid user_id FK
        varchar title
        timestamp created_at
        timestamp updated_at
    }
    
    messages {
        uuid id PK
        uuid conversation_id FK
        varchar role
        text content
        jsonb sources
        timestamp created_at
    }
    
    bookmarks {
        uuid id PK
        uuid user_id FK
        uuid conversation_id FK
        varchar title
        text notes
        timestamp created_at
    }
    
    user_activity_log {
        uuid id PK
        uuid user_id FK
        varchar activity_type
        inet ip_address
        text user_agent
        jsonb metadata
        timestamp created_at
    }
```

## Patient Database (`patient_data`)

### Core Clinical Tables

```mermaid
erDiagram
    patients ||--o{ diagnoses : "has"
    patients ||--o{ medications : "prescribed"
    patients ||--o{ encounters : "attends"
    patients ||--o{ lab_results : "receives"
    patients ||--o{ allergies : "has"
    patients ||--o{ vitals : "recorded"
    encounters ||--o{ lab_results : "orders"
    encounters ||--o{ vitals : "measured_during"
    
    patients {
        uuid id PK
        varchar mrn UK
        varchar first_name
        varchar last_name
        date date_of_birth
        varchar gender
        varchar address_line1
        varchar address_city
        varchar address_state
        varchar address_zip
        varchar phone
        varchar email
        varchar emergency_contact_name
        varchar emergency_contact_phone
        timestamp created_at
        timestamp updated_at
    }
    
    diagnoses {
        uuid id PK
        uuid patient_id FK
        varchar icd10_code
        text description
        date diagnosed_date
        varchar diagnosed_by
        varchar status
        text notes
        timestamp created_at
        timestamp updated_at
    }
    
    medications {
        uuid id PK
        uuid patient_id FK
        varchar medication_name
        varchar generic_name
        varchar dosage
        varchar frequency
        varchar route
        date start_date
        date end_date
        varchar prescriber
        varchar pharmacy
        integer refills_remaining
        varchar status
        boolean sc_related
        uuid sc_disability_id FK
        text sc_notes
        text notes
        timestamp created_at
        timestamp updated_at
    }
    
    encounters {
        uuid id PK
        uuid patient_id FK
        varchar encounter_type
        timestamp encounter_date
        varchar provider
        varchar department
        text chief_complaint
        text assessment
        text plan
        text notes
        date follow_up_date
        varchar status
        timestamp created_at
        timestamp updated_at
    }
    
    lab_results {
        uuid id PK
        uuid patient_id FK
        uuid encounter_id FK
        varchar test_name
        varchar test_code
        varchar result_value
        decimal result_numeric
        varchar unit
        varchar reference_range
        varchar abnormal_flag
        timestamp result_date
        varchar ordering_provider
        varchar performing_lab
        varchar status
        text notes
        timestamp created_at
        timestamp updated_at
    }
    
    allergies {
        uuid id PK
        uuid patient_id FK
        varchar allergen
        varchar allergen_type
        varchar reaction
        varchar severity
        date onset_date
        varchar status
        text notes
        timestamp created_at
        timestamp updated_at
    }
    
    vitals {
        uuid id PK
        uuid patient_id FK
        uuid encounter_id FK
        timestamp recorded_at
        integer blood_pressure_systolic
        integer blood_pressure_diastolic
        integer heart_rate
        integer respiratory_rate
        decimal temperature
        varchar temperature_unit
        decimal oxygen_saturation
        decimal height_inches
        decimal weight_lbs
        decimal bmi
        integer pain_level
        varchar recorded_by
        text notes
        timestamp created_at
    }
```

### VA Service-Connected Care Tables

```mermaid
erDiagram
    patients ||--o{ military_service : "served"
    patients ||--o{ rated_disabilities : "has_rating"
    patients ||--o{ special_authorities : "eligible_for"
    patients ||--|| va_eligibility : "enrolled_in"
    patients ||--o{ clinical_reminders : "needs"
    vba_disability_codes ||--o{ rated_disabilities : "defines"
    rated_disabilities ||--o{ rated_disabilities : "secondary_to"
    rated_disabilities ||--o{ clinical_reminders : "tracked_by"
    rated_disabilities ||--o{ medications : "related_to"
    encounters ||--|| service_connection_determinations : "documented_in"
    patients ||--o{ service_connection_determinations : "evaluated_for"
    rated_disabilities ||--o{ service_connection_determinations : "addressed_in"
    presumptive_conditions }o--|| vba_disability_codes : "mapped_to"
    
    military_service {
        uuid id PK
        uuid patient_id FK
        varchar branch
        date service_start_date
        date service_end_date
        varchar service_type
        varchar discharge_type
        varchar primary_unit
        varchar theater
        boolean combat_exposure
        boolean verified
        date verification_date
        timestamp created_at
        timestamp updated_at
    }
    
    vba_disability_codes {
        varchar code PK
        text description
        varchar category
        varchar body_system
        text_array icd10_mappings
        timestamp created_at
    }
    
    rated_disabilities {
        uuid id PK
        uuid patient_id FK
        varchar vba_code FK
        text description
        integer rating_percentage
        date effective_date
        varchar connection_type
        uuid secondary_to_id FK
        varchar presumptive_basis
        varchar status
        timestamp created_at
        timestamp updated_at
    }
    
    special_authorities {
        uuid id PK
        uuid patient_id FK
        varchar authority_type
        boolean verified
        date verification_date
        varchar verification_source
        varchar exposure_location
        date exposure_start_date
        date exposure_end_date
        text exposure_details
        date registry_exam_date
        varchar registry_exam_location
        varchar status
        timestamp created_at
        timestamp updated_at
    }
    
    va_eligibility {
        uuid id PK
        uuid patient_id FK "UK"
        varchar primary_eligibility
        date enrollment_date
        integer priority_group
        varchar enrollment_status
        integer combined_sc_percentage
        varchar means_test_status
        date means_test_date
        varchar icn
        varchar edipi
        timestamp created_at
        timestamp updated_at
    }
    
    service_connection_determinations {
        uuid id PK
        uuid encounter_id FK "UK"
        uuid patient_id FK
        boolean related_to_sc_disability
        boolean related_to_agent_orange
        boolean related_to_ionizing_radiation
        boolean related_to_shad
        boolean related_to_camp_lejeune
        boolean related_to_toxic_airborne_hazards
        boolean related_to_compact_act
        uuid_array sc_disabilities_addressed
        boolean ai_recommended_sc_related
        decimal ai_confidence_score
        text ai_rationale
        boolean provider_override
        text provider_rationale
        text determination_notes
        varchar documenting_provider
        timestamp determination_date
        varchar review_status
        varchar reviewer
        timestamp review_date
        text review_notes
        timestamp created_at
        timestamp updated_at
    }
    
    presumptive_conditions {
        uuid id PK
        varchar exposure_type
        varchar condition_name
        text_array icd10_codes
        varchar vba_code FK
        varchar cfr_citation
        date effective_date
        text service_location
        date service_date_start
        date service_date_end
        integer minimum_service_days
        text notes
        timestamp created_at
    }
    
    clinical_reminders {
        uuid id PK
        uuid patient_id FK
        varchar reminder_name
        varchar reminder_type
        boolean sc_related
        uuid sc_disability_id FK
        date due_date
        date last_completed_date
        date next_due_date
        integer frequency_days
        varchar status
        timestamp resolved_date
        varchar resolved_by
        text resolution_notes
        timestamp created_at
        timestamp updated_at
    }
```

## Cross-Database Relationships

**Note:** The `user_data` and `patient_data` databases are separate PostgreSQL databases. There is no direct foreign key relationship between them at the database level. 

Application-level relationships:
- Users (clinical staff) interact with patient data through the application layer
- Audit trails may reference both user IDs and patient IDs in application logs
- The `documenting_provider` and similar varchar fields in patient tables store provider names, not user IDs

## Rendering Options

This diagram can be viewed in:

1. **GitHub/GitLab** - Renders automatically in markdown preview
2. **VS Code** - Install "Markdown Preview Mermaid Support" extension
3. **Mermaid Live Editor** - https://mermaid.live/
4. **Documentation sites** - MkDocs, Docusaurus, etc. with Mermaid plugin
5. **CLI Export** - Use `mmdc` (Mermaid CLI) to export to PNG/SVG:
   ```bash
   npm install -g @mermaid-js/mermaid-cli
   mmdc -i docs/database-diagram.md -o docs/database-diagram.png
   ```

## Alternative: Generate from Schema

To auto-generate diagrams from your actual database schema:

```bash
# Install tb-mermaid
npm install -g tbls

# Generate Mermaid ERD from live database
tbls doc postgres://user:pass@localhost:5432/patient_data --format mermaid

# Or use schemacrawler
schemacrawler --server=postgresql --database=patient_data --command=schema --output-format=png
```

## Terraform/IaC Integration

To integrate this into your Terraform workflow:

```hcl
# In your terraform configuration
resource "local_file" "db_diagram" {
  content  = file("${path.module}/../../docs/database-diagram.md")
  filename = "${path.module}/outputs/database-diagram.md"
}

# Generate PNG during terraform apply
resource "null_resource" "generate_diagram_png" {
  provisioner "local-exec" {
    command = "mmdc -i docs/database-diagram.md -o docs/database-diagram.png"
  }
  
  depends_on = [local_file.db_diagram]
}
```
