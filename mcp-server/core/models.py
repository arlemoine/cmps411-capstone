"""
SQLAlchemy ORM Models

Maps database tables to Python classes for type-safe, SQL-injection-proof queries.

Why ORM?
1. **SQL Injection Prevention**: Uses parameterized queries automatically
2. **Type Safety**: IDE autocomplete, type hints, compile-time checks
3. **Readability**: patient.first_name vs row[2]
4. **Relationships**: Foreign keys handled automatically

Example Usage:
    # BAD (SQL Injection Risk)
    query = f"SELECT * FROM patients WHERE mrn = '{user_input}'"

    # GOOD (ORM - Safe)
    patient = await db.execute(select(Patient).where(Patient.mrn == user_input))
"""

from sqlalchemy import Column, String, Integer, Date, DateTime, Boolean, Numeric, Text, ForeignKey, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime, date
import uuid

from core.db_utils import Base


# ============================================================
# Patient Demographics
# ============================================================

class Patient(Base):
    """Patient demographics and contact information"""
    __tablename__ = "patients"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    mrn = Column(String(50), unique=True, nullable=False, index=True)  # Medical Record Number
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    date_of_birth = Column(Date, nullable=False, index=True)
    gender = Column(String(20))
    address_line1 = Column(String(200))
    address_city = Column(String(100))
    address_state = Column(String(50))
    address_zip = Column(String(20))
    phone = Column(String(20))
    email = Column(String(100))
    emergency_contact_name = Column(String(200))
    emergency_contact_phone = Column(String(20))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships (allows accessing related records)
    medications = relationship("Medication", back_populates="patient", cascade="all, delete-orphan")
    lab_results = relationship("LabResult", back_populates="patient", cascade="all, delete-orphan")
    encounters = relationship("Encounter", back_populates="patient", cascade="all, delete-orphan")
    diagnoses = relationship("Diagnosis", back_populates="patient", cascade="all, delete-orphan")
    allergies = relationship("Allergy", back_populates="patient", cascade="all, delete-orphan")
    vitals = relationship("Vital", back_populates="patient", cascade="all, delete-orphan")
    va_eligibility = relationship("VAEligibility", back_populates="patient", uselist=False, cascade="all, delete-orphan")
    rated_disabilities = relationship("RatedDisability", back_populates="patient", cascade="all, delete-orphan")
    military_service = relationship("MilitaryService", back_populates="patient", cascade="all, delete-orphan")


# ============================================================
# Clinical Data
# ============================================================

class Medication(Base):
    """Patient medications"""
    __tablename__ = "medications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    medication_name = Column(String(200), nullable=False, index=True)
    generic_name = Column(String(200))
    dosage = Column(String(100))
    frequency = Column(String(100))
    route = Column(String(50))
    start_date = Column(Date, nullable=False)
    end_date = Column(Date)
    prescriber = Column(String(100))
    pharmacy = Column(String(200))
    refills_remaining = Column(Integer, default=0)
    status = Column(String(20), default="active", index=True)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    # Service connection tracking
    sc_related = Column(Boolean, default=False, index=True)
    sc_disability_id = Column(UUID(as_uuid=True), ForeignKey("rated_disabilities.id"))
    sc_notes = Column(Text)

    patient = relationship("Patient", back_populates="medications")


class LabResult(Base):
    """Laboratory test results"""
    __tablename__ = "lab_results"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(UUID(as_uuid=True), ForeignKey("encounters.id"))
    test_name = Column(String(100), nullable=False, index=True)
    test_code = Column(String(20))
    result_value = Column(String(50))
    result_numeric = Column(Numeric(10, 4))
    unit = Column(String(20))
    reference_range = Column(String(50))
    abnormal_flag = Column(String(10), index=True)  # L, H, LL, HH, N
    result_date = Column(DateTime, nullable=False, index=True)
    ordering_provider = Column(String(100))
    performing_lab = Column(String(200))
    status = Column(String(20), default="final")
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="lab_results")
    encounter = relationship("Encounter")


class Encounter(Base):
    """Healthcare visits/encounters"""
    __tablename__ = "encounters"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_type = Column(String(50), nullable=False, index=True)
    encounter_date = Column(DateTime, nullable=False, index=True)
    provider = Column(String(100), index=True)
    department = Column(String(100))
    chief_complaint = Column(Text)
    assessment = Column(Text)
    plan = Column(Text)
    notes = Column(Text)
    follow_up_date = Column(Date)
    status = Column(String(20), default="completed")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="encounters")


class Diagnosis(Base):
    """Patient diagnoses with ICD-10 codes"""
    __tablename__ = "diagnoses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    icd10_code = Column(String(10), nullable=False, index=True)
    description = Column(Text)
    diagnosed_date = Column(Date, nullable=False, index=True)
    diagnosed_by = Column(String(100))
    status = Column(String(20), default="active", index=True)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="diagnoses")


class Allergy(Base):
    """Patient allergies and reactions"""
    __tablename__ = "allergies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    allergen = Column(String(200), nullable=False, index=True)
    allergen_type = Column(String(50))  # medication, food, environmental, other
    reaction = Column(String(200))
    severity = Column(String(20))  # mild, moderate, severe, life_threatening
    onset_date = Column(Date)
    status = Column(String(20), default="active")
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="allergies")


class Vital(Base):
    """Vital signs measurements"""
    __tablename__ = "vitals"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(UUID(as_uuid=True), ForeignKey("encounters.id"))
    recorded_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    blood_pressure_systolic = Column(Integer)
    blood_pressure_diastolic = Column(Integer)
    heart_rate = Column(Integer)
    respiratory_rate = Column(Integer)
    temperature = Column(Numeric(4, 1))
    temperature_unit = Column(String(1), default="F")
    oxygen_saturation = Column(Numeric(5, 2))
    height_inches = Column(Numeric(5, 2))
    weight_lbs = Column(Numeric(6, 2))
    bmi = Column(Numeric(5, 2))
    pain_level = Column(Integer)  # 0-10 scale
    recorded_by = Column(String(100))
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="vitals")
    encounter = relationship("Encounter")


# ============================================================
# VA-Specific Data
# ============================================================

class VAEligibility(Base):
    """VA enrollment and eligibility information"""
    __tablename__ = "va_eligibility"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    primary_eligibility = Column(String(100), nullable=False)
    enrollment_date = Column(Date)
    priority_group = Column(Integer, index=True)  # 1-8
    enrollment_status = Column(String(50), default="ENROLLED")
    combined_sc_percentage = Column(Integer, default=0, index=True)  # 0-100%
    means_test_status = Column(String(50))
    means_test_date = Column(Date)
    icn = Column(String(50))  # Integration Control Number
    edipi = Column(String(20))  # DoD ID
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="va_eligibility")


class RatedDisability(Base):
    """Service-connected disability ratings"""
    __tablename__ = "rated_disabilities"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    vba_code = Column(String(10), nullable=False, index=True)
    description = Column(Text)
    rating_percentage = Column(Integer, nullable=False, index=True)  # 0, 10, 20, ..., 100
    effective_date = Column(Date, nullable=False)
    connection_type = Column(String(50), default="DIRECT", index=True)  # DIRECT, SECONDARY, PRESUMPTIVE
    secondary_to_id = Column(UUID(as_uuid=True), ForeignKey("rated_disabilities.id"))
    presumptive_basis = Column(String(100))
    status = Column(String(20), default="ACTIVE")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="rated_disabilities")


class MilitaryService(Base):
    """Military service history"""
    __tablename__ = "military_service"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    branch = Column(String(50), nullable=False, index=True)
    service_start_date = Column(Date, nullable=False)
    service_end_date = Column(Date)
    service_type = Column(String(50), default="ACTIVE_DUTY")
    discharge_type = Column(String(50))
    primary_unit = Column(String(200))
    theater = Column(String(100), index=True)  # Combat theater
    combat_exposure = Column(Boolean, default=False)
    verified = Column(Boolean, default=False)
    verification_date = Column(Date)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="military_service")


class SpecialAuthority(Base):
    """Special authority eligibilities (Agent Orange, burn pits, etc.)"""
    __tablename__ = "special_authorities"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    authority_type = Column(String(50), nullable=False, index=True)
    verified = Column(Boolean, default=False)
    verification_date = Column(Date)
    verification_source = Column(String(200))
    exposure_location = Column(String(200))
    exposure_start_date = Column(Date)
    exposure_end_date = Column(Date)
    exposure_details = Column(Text)
    registry_exam_date = Column(Date)
    registry_exam_location = Column(String(200))
    status = Column(String(20), default="ACTIVE")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class ServiceConnectionDetermination(Base):
    """Service connection determination per encounter"""
    __tablename__ = "service_connection_determinations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    encounter_id = Column(UUID(as_uuid=True), ForeignKey("encounters.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    related_to_sc_disability = Column(Boolean)
    related_to_agent_orange = Column(Boolean)
    related_to_ionizing_radiation = Column(Boolean)
    related_to_shad = Column(Boolean)
    related_to_camp_lejeune = Column(Boolean)
    related_to_toxic_airborne_hazards = Column(Boolean)
    ai_recommended_sc_related = Column(Boolean)
    ai_confidence_score = Column(Numeric(5, 4))
    ai_rationale = Column(Text)
    provider_override = Column(Boolean, default=False)
    provider_rationale = Column(Text)
    determination_notes = Column(Text)
    documenting_provider = Column(String(100))
    determination_date = Column(DateTime, default=datetime.utcnow)
    review_status = Column(String(50), default="PENDING", index=True)
    reviewer = Column(String(100))
    review_date = Column(DateTime)
    review_notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class PresumptiveCondition(Base):
    """Reference table for presumptive service-connected conditions"""
    __tablename__ = "presumptive_conditions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    exposure_type = Column(String(50), nullable=False, index=True)
    condition_name = Column(String(200), nullable=False)
    icd10_codes = Column(Text)  # Array stored as text
    vba_code = Column(String(10))
    cfr_citation = Column(String(100))
    effective_date = Column(Date)
    service_location = Column(Text)
    service_date_start = Column(Date)
    service_date_end = Column(Date)
    minimum_service_days = Column(Integer)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class ClinicalReminder(Base):
    """Clinical reminders for follow-up care"""
    __tablename__ = "clinical_reminders"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    reminder_name = Column(String(200), nullable=False)
    reminder_type = Column(String(50))
    sc_related = Column(Boolean, default=False, index=True)
    sc_disability_id = Column(UUID(as_uuid=True), ForeignKey("rated_disabilities.id"))
    due_date = Column(Date, index=True)
    last_completed_date = Column(Date)
    next_due_date = Column(Date)
    frequency_days = Column(Integer)
    status = Column(String(20), default="DUE", index=True)
    resolved_date = Column(DateTime)
    resolved_by = Column(String(100))
    resolution_notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class VBADisabilityCode(Base):
    """Reference table for VBA disability codes"""
    __tablename__ = "vba_disability_codes"

    code = Column(String(10), primary_key=True)
    description = Column(Text, nullable=False)
    category = Column(String(100))
    body_system = Column(String(100))
    icd10_mappings = Column(Text)  # Array stored as text
    created_at = Column(DateTime, default=datetime.utcnow)


# ============================================================
# Helper Functions
# ============================================================

def to_dict(model_instance) -> dict:
    """
    Convert SQLAlchemy model instance to dictionary.

    Useful for returning JSON responses from FastAPI.

    Args:
        model_instance: Any SQLAlchemy model instance

    Returns:
        dict: Dictionary representation of the model
    """
    result = {}
    for column in model_instance.__table__.columns:
        value = getattr(model_instance, column.name)

        # Convert special types to JSON-serializable formats
        if isinstance(value, uuid.UUID):
            result[column.name] = str(value)
        elif isinstance(value, (datetime, date)):
            result[column.name] = value.isoformat() if value else None
        else:
            result[column.name] = value

    return result
