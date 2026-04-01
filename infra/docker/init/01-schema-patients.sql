-- Healthcare AI Capstone - Patient Data Database Schema
-- This script creates the clinical data tables for MCP tools
-- Database: patient_data

-- Connect to patient_data database
\c patient_data

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Patients table
CREATE TABLE IF NOT EXISTS patients (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    mrn VARCHAR(50) UNIQUE NOT NULL,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    date_of_birth DATE NOT NULL,
    gender VARCHAR(20),
    address_line1 VARCHAR(200),
    address_city VARCHAR(100),
    address_state VARCHAR(50),
    address_zip VARCHAR(20),
    phone VARCHAR(30),
    email VARCHAR(100),
    emergency_contact_name VARCHAR(200),
    emergency_contact_phone VARCHAR(30),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create index on commonly searched fields
CREATE INDEX idx_patients_mrn ON patients(mrn);
CREATE INDEX idx_patients_name ON patients(last_name, first_name);
CREATE INDEX idx_patients_dob ON patients(date_of_birth);

-- Diagnoses table
CREATE TABLE IF NOT EXISTS diagnoses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    icd10_code VARCHAR(10) NOT NULL,
    description TEXT,
    diagnosed_date DATE NOT NULL,
    diagnosed_by VARCHAR(100),
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'resolved', 'chronic')),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_diagnoses_patient ON diagnoses(patient_id);
CREATE INDEX idx_diagnoses_icd10 ON diagnoses(icd10_code);
CREATE INDEX idx_diagnoses_status ON diagnoses(status);
CREATE INDEX idx_diagnoses_date ON diagnoses(diagnosed_date);

-- Medications table
CREATE TABLE IF NOT EXISTS medications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    medication_name VARCHAR(200) NOT NULL,
    generic_name VARCHAR(200),
    dosage VARCHAR(100),
    frequency VARCHAR(100),
    route VARCHAR(50),
    start_date DATE NOT NULL,
    end_date DATE,
    prescriber VARCHAR(100),
    pharmacy VARCHAR(200),
    refills_remaining INTEGER DEFAULT 0,
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'discontinued', 'completed', 'on_hold')),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_medications_patient ON medications(patient_id);
CREATE INDEX idx_medications_name ON medications(medication_name);
CREATE INDEX idx_medications_status ON medications(status);

-- Encounters table
CREATE TABLE IF NOT EXISTS encounters (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    encounter_type VARCHAR(50) NOT NULL CHECK (encounter_type IN ('office_visit', 'emergency', 'inpatient', 'telehealth', 'lab_only', 'imaging', 'procedure')),
    encounter_date TIMESTAMP NOT NULL,
    provider VARCHAR(100),
    department VARCHAR(100),
    chief_complaint TEXT,
    assessment TEXT,
    plan TEXT,
    notes TEXT,
    follow_up_date DATE,
    status VARCHAR(20) DEFAULT 'completed' CHECK (status IN ('scheduled', 'in_progress', 'completed', 'cancelled', 'no_show')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_encounters_patient ON encounters(patient_id);
CREATE INDEX idx_encounters_date ON encounters(encounter_date);
CREATE INDEX idx_encounters_type ON encounters(encounter_type);
CREATE INDEX idx_encounters_provider ON encounters(provider);

-- Lab results table
CREATE TABLE IF NOT EXISTS lab_results (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    encounter_id UUID REFERENCES encounters(id),
    test_name VARCHAR(100) NOT NULL,
    test_code VARCHAR(20),
    result_value VARCHAR(50),
    result_numeric DECIMAL(10, 4),
    unit VARCHAR(20),
    reference_range VARCHAR(50),
    abnormal_flag VARCHAR(10) CHECK (abnormal_flag IN ('L', 'H', 'LL', 'HH', 'N', NULL)),
    result_date TIMESTAMP NOT NULL,
    ordering_provider VARCHAR(100),
    performing_lab VARCHAR(200),
    status VARCHAR(20) DEFAULT 'final' CHECK (status IN ('pending', 'preliminary', 'final', 'corrected', 'cancelled')),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_lab_results_patient ON lab_results(patient_id);
CREATE INDEX idx_lab_results_test ON lab_results(test_name);
CREATE INDEX idx_lab_results_date ON lab_results(result_date);
CREATE INDEX idx_lab_results_abnormal ON lab_results(abnormal_flag);

-- Allergies table
CREATE TABLE IF NOT EXISTS allergies (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    allergen VARCHAR(200) NOT NULL,
    allergen_type VARCHAR(50) CHECK (allergen_type IN ('medication', 'food', 'environmental', 'other')),
    reaction VARCHAR(200),
    severity VARCHAR(20) CHECK (severity IN ('mild', 'moderate', 'severe', 'life_threatening')),
    onset_date DATE,
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'resolved')),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_allergies_patient ON allergies(patient_id);
CREATE INDEX idx_allergies_allergen ON allergies(allergen);

-- Vitals table
CREATE TABLE IF NOT EXISTS vitals (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    encounter_id UUID REFERENCES encounters(id),
    recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    blood_pressure_systolic INTEGER,
    blood_pressure_diastolic INTEGER,
    heart_rate INTEGER,
    respiratory_rate INTEGER,
    temperature DECIMAL(4, 1),
    temperature_unit VARCHAR(1) DEFAULT 'F' CHECK (temperature_unit IN ('F', 'C')),
    oxygen_saturation DECIMAL(5, 2),
    height_inches DECIMAL(5, 2),
    weight_lbs DECIMAL(6, 2),
    bmi DECIMAL(5, 2),
    pain_level INTEGER CHECK (pain_level BETWEEN 0 AND 10),
    recorded_by VARCHAR(100),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_vitals_patient ON vitals(patient_id);
CREATE INDEX idx_vitals_date ON vitals(recorded_at);

-- Create updated_at trigger function
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Apply trigger to tables with updated_at
CREATE TRIGGER update_patients_updated_at BEFORE UPDATE ON patients FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_diagnoses_updated_at BEFORE UPDATE ON diagnoses FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_medications_updated_at BEFORE UPDATE ON medications FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_encounters_updated_at BEFORE UPDATE ON encounters FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_lab_results_updated_at BEFORE UPDATE ON lab_results FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_allergies_updated_at BEFORE UPDATE ON allergies FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- =============================================================================
-- VA SERVICE-CONNECTED CARE TABLES
-- Added for SCCE (Service-Connected Condition Eligibility) workflows
-- =============================================================================

-- VBA Disability Codes Reference Table
-- Lookup table of VBA disability rating codes and their definitions
CREATE TABLE IF NOT EXISTS vba_disability_codes (
    code VARCHAR(10) PRIMARY KEY,
    description TEXT NOT NULL,
    category VARCHAR(100),
    body_system VARCHAR(100),
    icd10_mappings TEXT[],
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Military Service History
-- Tracks military service periods for each veteran patient
CREATE TABLE IF NOT EXISTS military_service (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    branch VARCHAR(50) NOT NULL CHECK (branch IN (
        'ARMY', 'NAVY', 'AIR_FORCE', 'MARINE_CORPS', 'COAST_GUARD',
        'SPACE_FORCE', 'NATIONAL_GUARD', 'RESERVES'
    )),
    service_start_date DATE NOT NULL,
    service_end_date DATE,
    service_type VARCHAR(50) DEFAULT 'ACTIVE_DUTY' CHECK (service_type IN (
        'ACTIVE_DUTY', 'RESERVE', 'NATIONAL_GUARD'
    )),
    discharge_type VARCHAR(50) CHECK (discharge_type IN (
        'HONORABLE', 'GENERAL', 'OTHER_THAN_HONORABLE',
        'BAD_CONDUCT', 'DISHONORABLE', 'UNCHARACTERIZED'
    )),
    primary_unit VARCHAR(200),
    theater VARCHAR(100),
    combat_exposure BOOLEAN DEFAULT FALSE,
    verified BOOLEAN DEFAULT FALSE,
    verification_date DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_military_service_patient ON military_service(patient_id);
CREATE INDEX idx_military_service_branch ON military_service(branch);
CREATE INDEX idx_military_service_theater ON military_service(theater);
CREATE INDEX idx_military_service_dates ON military_service(service_start_date, service_end_date);

-- Rated Disabilities
-- Tracks each patient's VBA-rated service-connected disabilities
CREATE TABLE IF NOT EXISTS rated_disabilities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    vba_code VARCHAR(10) NOT NULL REFERENCES vba_disability_codes(code),
    description TEXT,
    rating_percentage INTEGER NOT NULL CHECK (rating_percentage BETWEEN 0 AND 100),
    effective_date DATE NOT NULL,
    connection_type VARCHAR(50) DEFAULT 'DIRECT' CHECK (connection_type IN (
        'DIRECT', 'SECONDARY', 'PRESUMPTIVE', 'AGGRAVATION'
    )),
    secondary_to_id UUID REFERENCES rated_disabilities(id),
    presumptive_basis VARCHAR(100),
    status VARCHAR(20) DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'STATIC', 'REEVALUATION_PENDING')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_rated_disabilities_patient ON rated_disabilities(patient_id);
CREATE INDEX idx_rated_disabilities_code ON rated_disabilities(vba_code);
CREATE INDEX idx_rated_disabilities_percentage ON rated_disabilities(rating_percentage);
CREATE INDEX idx_rated_disabilities_connection ON rated_disabilities(connection_type);

-- Special Authorities
-- Tracks special authority eligibilities (Agent Orange, Camp Lejeune, etc.)
CREATE TABLE IF NOT EXISTS special_authorities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    authority_type VARCHAR(50) NOT NULL CHECK (authority_type IN (
        'AGENT_ORANGE', 'IONIZING_RADIATION', 'SHAD', 'CAMP_LEJEUNE',
        'TOXIC_AIRBORNE_HAZARDS', 'COMPACT_ACT', 'COMBAT_VETERAN',
        'PURPLE_HEART', 'POW', 'MST'
    )),
    verified BOOLEAN DEFAULT FALSE,
    verification_date DATE,
    verification_source VARCHAR(200),
    exposure_location VARCHAR(200),
    exposure_start_date DATE,
    exposure_end_date DATE,
    exposure_details TEXT,
    registry_exam_date DATE,
    registry_exam_location VARCHAR(200),
    status VARCHAR(20) DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'PENDING_VERIFICATION', 'INACTIVE')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(patient_id, authority_type)
);

CREATE INDEX idx_special_authorities_patient ON special_authorities(patient_id);
CREATE INDEX idx_special_authorities_type ON special_authorities(authority_type);

-- VA Eligibility
-- Tracks VA enrollment status and eligibility information
CREATE TABLE IF NOT EXISTS va_eligibility (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID UNIQUE NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    primary_eligibility VARCHAR(100) NOT NULL,
    enrollment_date DATE,
    priority_group INTEGER CHECK (priority_group BETWEEN 1 AND 8),
    enrollment_status VARCHAR(50) DEFAULT 'ENROLLED' CHECK (enrollment_status IN (
        'ENROLLED', 'PENDING', 'REJECTED', 'CANCELLED'
    )),
    combined_sc_percentage INTEGER DEFAULT 0 CHECK (combined_sc_percentage BETWEEN 0 AND 100),
    means_test_status VARCHAR(50) CHECK (means_test_status IN (
        'REQUIRED', 'NOT_REQUIRED_SC_50_PLUS', 'NOT_REQUIRED_EXEMPT',
        'COPAY_REQUIRED', 'COPAY_EXEMPT'
    )),
    means_test_date DATE,
    icn VARCHAR(50),
    edipi VARCHAR(20),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_va_eligibility_patient ON va_eligibility(patient_id);
CREATE INDEX idx_va_eligibility_priority ON va_eligibility(priority_group);
CREATE INDEX idx_va_eligibility_sc_percentage ON va_eligibility(combined_sc_percentage);

-- Service Connection Determinations
-- Tracks "care related to" responses for each encounter
CREATE TABLE IF NOT EXISTS service_connection_determinations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    encounter_id UUID UNIQUE NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    related_to_sc_disability BOOLEAN,
    related_to_agent_orange BOOLEAN,
    related_to_ionizing_radiation BOOLEAN,
    related_to_shad BOOLEAN,
    related_to_camp_lejeune BOOLEAN,
    related_to_toxic_airborne_hazards BOOLEAN,
    related_to_compact_act BOOLEAN,
    sc_disabilities_addressed UUID[],
    ai_recommended_sc_related BOOLEAN,
    ai_confidence_score DECIMAL(5, 4),
    ai_rationale TEXT,
    provider_override BOOLEAN DEFAULT FALSE,
    provider_rationale TEXT,
    determination_notes TEXT,
    documenting_provider VARCHAR(100),
    determination_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    review_status VARCHAR(50) DEFAULT 'PENDING' CHECK (review_status IN (
        'PENDING', 'APPROVED', 'REJECTED', 'NEEDS_CORRECTION'
    )),
    reviewer VARCHAR(100),
    review_date TIMESTAMP,
    review_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_sc_determinations_encounter ON service_connection_determinations(encounter_id);
CREATE INDEX idx_sc_determinations_patient ON service_connection_determinations(patient_id);
CREATE INDEX idx_sc_determinations_sc_related ON service_connection_determinations(related_to_sc_disability);
CREATE INDEX idx_sc_determinations_review ON service_connection_determinations(review_status);

-- Presumptive Conditions Reference Table
-- Reference table for conditions presumed to be service-connected based on specific exposures
CREATE TABLE IF NOT EXISTS presumptive_conditions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    exposure_type VARCHAR(50) NOT NULL CHECK (exposure_type IN (
        'AGENT_ORANGE', 'IONIZING_RADIATION', 'CAMP_LEJEUNE',
        'GULF_WAR', 'TOXIC_AIRBORNE_HAZARDS', 'COMPACT_ACT'
    )),
    condition_name VARCHAR(200) NOT NULL,
    icd10_codes TEXT[],
    vba_code VARCHAR(10),
    cfr_citation VARCHAR(100),
    effective_date DATE,
    service_location TEXT,
    service_date_start DATE,
    service_date_end DATE,
    minimum_service_days INTEGER,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_presumptive_conditions_exposure ON presumptive_conditions(exposure_type);
CREATE INDEX idx_presumptive_conditions_icd10 ON presumptive_conditions USING GIN(icd10_codes);

-- Clinical Reminders
-- Tracks clinical reminders for patients (SC-related follow-ups)
CREATE TABLE IF NOT EXISTS clinical_reminders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    reminder_name VARCHAR(200) NOT NULL,
    reminder_type VARCHAR(50) CHECK (reminder_type IN (
        'SCREENING', 'FOLLOW_UP', 'IMMUNIZATION', 'LAB_DUE',
        'MEDICATION_REVIEW', 'ANNUAL_EXAM', 'SC_FOLLOW_UP'
    )),
    sc_related BOOLEAN DEFAULT FALSE,
    sc_disability_id UUID REFERENCES rated_disabilities(id),
    due_date DATE,
    last_completed_date DATE,
    next_due_date DATE,
    frequency_days INTEGER,
    status VARCHAR(20) DEFAULT 'DUE' CHECK (status IN (
        'DUE', 'OVERDUE', 'COMPLETED', 'DEFERRED', 'NOT_APPLICABLE'
    )),
    resolved_date TIMESTAMP,
    resolved_by VARCHAR(100),
    resolution_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_clinical_reminders_patient ON clinical_reminders(patient_id);
CREATE INDEX idx_clinical_reminders_status ON clinical_reminders(status);
CREATE INDEX idx_clinical_reminders_due ON clinical_reminders(due_date);
CREATE INDEX idx_clinical_reminders_sc ON clinical_reminders(sc_related);

-- Add SC linkage columns to medications table
ALTER TABLE medications
ADD COLUMN IF NOT EXISTS sc_related BOOLEAN DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS sc_disability_id UUID REFERENCES rated_disabilities(id),
ADD COLUMN IF NOT EXISTS sc_notes TEXT;

CREATE INDEX IF NOT EXISTS idx_medications_sc ON medications(sc_related);

-- Apply triggers to new tables
CREATE TRIGGER update_military_service_updated_at BEFORE UPDATE ON military_service FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_rated_disabilities_updated_at BEFORE UPDATE ON rated_disabilities FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_special_authorities_updated_at BEFORE UPDATE ON special_authorities FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_va_eligibility_updated_at BEFORE UPDATE ON va_eligibility FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_sc_determinations_updated_at BEFORE UPDATE ON service_connection_determinations FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_clinical_reminders_updated_at BEFORE UPDATE ON clinical_reminders FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- =============================================================================
-- REFERENCE DATA: VBA DISABILITY CODES
-- =============================================================================

INSERT INTO vba_disability_codes (code, description, category, body_system, icd10_mappings) VALUES
('9411', 'Post-Traumatic Stress Disorder (PTSD)', 'Mental Health', 'Mental Disorders', ARRAY['F43.10', 'F43.11', 'F43.12']),
('9434', 'Major Depressive Disorder', 'Mental Health', 'Mental Disorders', ARRAY['F32.0', 'F32.1', 'F32.2', 'F33.0']),
('7913', 'Diabetes Mellitus Type II', 'Endocrine', 'Endocrine System', ARRAY['E11.9', 'E11.65', 'E11.21', 'E11.40']),
('7101', 'Hypertensive Vascular Disease', 'Cardiovascular', 'Cardiovascular System', ARRAY['I10', 'I11.9', 'I13.10']),
('7005', 'Arteriosclerotic Heart Disease (CAD)', 'Cardiovascular', 'Cardiovascular System', ARRAY['I25.10', 'I25.5', 'I25.9']),
('6100', 'Hearing Loss, Bilateral', 'Sensory', 'Ear', ARRAY['H90.3', 'H91.90', 'H91.10']),
('6260', 'Tinnitus', 'Sensory', 'Ear', ARRAY['H93.19', 'H93.11', 'H93.12']),
('5237', 'Lumbosacral Strain', 'Musculoskeletal', 'Spine', ARRAY['M54.5', 'M54.50', 'M54.51']),
('5242', 'Degenerative Arthritis of the Spine', 'Musculoskeletal', 'Spine', ARRAY['M47.816', 'M47.817', 'M51.36']),
('5260', 'Knee, Limitation of Flexion', 'Musculoskeletal', 'Lower Extremity', ARRAY['M17.11', 'M17.12', 'M17.9']),
('5003', 'Arthritis, Degenerative', 'Musculoskeletal', 'Multiple', ARRAY['M15.0', 'M19.90', 'M19.91']),
('8520', 'Sciatic Nerve Paralysis', 'Neurological', 'Peripheral Nerves', ARRAY['G57.00', 'G57.01', 'G57.02']),
('6602', 'Asthma, Bronchial', 'Respiratory', 'Respiratory System', ARRAY['J45.20', 'J45.30', 'J45.40']),
('6604', 'Chronic Obstructive Pulmonary Disease', 'Respiratory', 'Respiratory System', ARRAY['J44.0', 'J44.1', 'J44.9']),
('7800', 'Skin Disorders, Disfiguring', 'Dermatological', 'Skin', ARRAY['L98.9', 'L70.8'])
ON CONFLICT (code) DO NOTHING;

-- =============================================================================
-- REFERENCE DATA: PRESUMPTIVE CONDITIONS
-- =============================================================================

-- Agent Orange Presumptive Conditions (38 CFR 3.309(e))
INSERT INTO presumptive_conditions (exposure_type, condition_name, icd10_codes, cfr_citation, service_location, service_date_start, service_date_end) VALUES
('AGENT_ORANGE', 'Type 2 Diabetes Mellitus', ARRAY['E11.9', 'E11.65', 'E11.21'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Ischemic Heart Disease', ARRAY['I25.10', 'I25.5', 'I25.9'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Parkinson''s Disease', ARRAY['G20', 'G21.9'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Prostate Cancer', ARRAY['C61'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Lung Cancer', ARRAY['C34.90', 'C34.10', 'C34.30'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Soft Tissue Sarcoma', ARRAY['C49.9', 'C49.0'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Non-Hodgkin''s Lymphoma', ARRAY['C85.90', 'C85.10'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Hodgkin''s Disease', ARRAY['C81.90', 'C81.10'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Chronic B-Cell Leukemias', ARRAY['C91.10', 'C91.11'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Multiple Myeloma', ARRAY['C90.00', 'C90.01'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Peripheral Neuropathy (Early-Onset)', ARRAY['G62.9', 'G60.9'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Chloracne', ARRAY['L70.8'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Porphyria Cutanea Tarda', ARRAY['E80.1'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'AL Amyloidosis', ARRAY['E85.4'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Bladder Cancer', ARRAY['C67.9', 'C67.0'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Hypothyroidism', ARRAY['E03.9', 'E03.8'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07'),
('AGENT_ORANGE', 'Hypertension', ARRAY['I10'], '38 CFR 3.309(e)', 'Vietnam, Thailand perimeter, Korean DMZ', '1962-01-09', '1975-05-07')
ON CONFLICT DO NOTHING;

-- Camp Lejeune Presumptive Conditions (38 CFR 3.309(f))
INSERT INTO presumptive_conditions (exposure_type, condition_name, icd10_codes, cfr_citation, service_location, service_date_start, service_date_end, minimum_service_days) VALUES
('CAMP_LEJEUNE', 'Bladder Cancer', ARRAY['C67.9', 'C67.0'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30),
('CAMP_LEJEUNE', 'Kidney Cancer', ARRAY['C64.9', 'C64.1'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30),
('CAMP_LEJEUNE', 'Liver Cancer', ARRAY['C22.9', 'C22.0'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30),
('CAMP_LEJEUNE', 'Non-Hodgkin''s Lymphoma', ARRAY['C85.90'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30),
('CAMP_LEJEUNE', 'Leukemia', ARRAY['C95.90', 'C91.00'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30),
('CAMP_LEJEUNE', 'Multiple Myeloma', ARRAY['C90.00'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30),
('CAMP_LEJEUNE', 'Parkinson''s Disease', ARRAY['G20'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30),
('CAMP_LEJEUNE', 'Aplastic Anemia', ARRAY['D61.9', 'D61.89'], '38 CFR 3.309(f)', 'Camp Lejeune, NC', '1953-08-01', '1987-12-31', 30)
ON CONFLICT DO NOTHING;

-- PACT Act / Toxic Airborne Hazards Presumptive Conditions
INSERT INTO presumptive_conditions (exposure_type, condition_name, icd10_codes, cfr_citation, service_location) VALUES
('TOXIC_AIRBORNE_HAZARDS', 'Asthma', ARRAY['J45.20', 'J45.30', 'J45.40'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Rhinitis', ARRAY['J31.0', 'J30.9'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Sinusitis (Chronic)', ARRAY['J32.9', 'J32.0'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Constrictive Bronchiolitis', ARRAY['J44.9'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Interstitial Lung Disease', ARRAY['J84.9', 'J84.10'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Head Cancer (any type)', ARRAY['C76.0'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Neck Cancer (any type)', ARRAY['C76.0'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Respiratory Cancer', ARRAY['C34.90', 'C34.10'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Glioblastoma', ARRAY['C71.9'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Lymphoma (any type)', ARRAY['C85.90', 'C81.90'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Kidney Cancer', ARRAY['C64.9'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Pancreatic Cancer', ARRAY['C25.9', 'C25.0'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Reproductive Cancer (any type)', ARRAY['C56.9', 'C62.90'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations'),
('TOXIC_AIRBORNE_HAZARDS', 'Melanoma', ARRAY['C43.9'], 'PACT Act', 'Southwest Asia, Afghanistan, other covered locations')
ON CONFLICT DO NOTHING;

-- Grant statements (run as admin after creating read-only user)
-- GRANT USAGE ON SCHEMA public TO mcp_readonly;
-- GRANT SELECT ON ALL TABLES IN SCHEMA public TO mcp_readonly;
-- ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO mcp_readonly;
