"""
Get Patient Full Info Tool

Get comprehensive information about one patient.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from datetime import date

from core.db_utils import get_db
from core.models import Patient, Medication, LabResult, Diagnosis, Vital, VAEligibility, to_dict
from core.audit import log_phi_access
from core.auth import get_current_user_id

# Create FastAPI router
router = APIRouter()


# ============================================================
# Response Models
# ============================================================

class PatientDemographics(BaseModel):
    """Patient demographics"""
    id: str
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: str
    age: int
    gender: str | None
    phone: str | None
    email: str | None
    address_line1: str | None
    address_city: str | None
    address_state: str | None
    address_zip: str | None


class MedicationInfo(BaseModel):
    """Medication information"""
    medication_name: str
    dosage: str | None
    frequency: str | None
    status: str
    start_date: str
    prescriber: str | None


class LabResultInfo(BaseModel):
    """Lab result information"""
    test_name: str
    result_value: str | None
    unit: str | None
    abnormal_flag: str | None
    result_date: str


class DiagnosisInfo(BaseModel):
    """Diagnosis information"""
    icd10_code: str
    description: str | None
    diagnosed_date: str
    status: str


class VitalInfo(BaseModel):
    """Vital signs information"""
    recorded_at: str
    blood_pressure: str | None
    heart_rate: int | None
    temperature: float | None
    weight_lbs: float | None
    oxygen_saturation: float | None


class VAEligibilityInfo(BaseModel):
    """VA eligibility information"""
    primary_eligibility: str
    priority_group: int | None
    enrollment_status: str
    combined_sc_percentage: int


class PatientFullInfo(BaseModel):
    """Complete patient information"""
    demographics: PatientDemographics
    va_eligibility: VAEligibilityInfo | None
    medications: list[MedicationInfo]
    recent_labs: list[LabResultInfo]
    diagnoses: list[DiagnosisInfo]
    recent_vitals: list[VitalInfo]


# ============================================================
# Helper Functions
# ============================================================

def calculate_age(birth_date: date) -> int:
    """Calculate age from date of birth"""
    today = date.today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


# ============================================================
# Tool Endpoints
# ============================================================

@router.get("/get_patient_full_info/{patient_id}", response_model=PatientFullInfo)
async def get_patient_full_info(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Get complete information about one patient.

    Returns:
    - Demographics (name, DOB, age, contact info)
    - VA Eligibility (priority group, SC percentage)
    - Active medications
    - Recent lab results (last 10)
    - Active diagnoses
    - Recent vital signs (last 5)

    Example:
    - `/tools/get_patient_full_info/uuid-abc-123`
    """

    # Get patient demographics
    patient_query = select(Patient).where(Patient.id == patient_id)
    patient_result = await db.execute(patient_query)
    patient = patient_result.scalar_one_or_none()

    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Get VA eligibility
    va_query = select(VAEligibility).where(VAEligibility.patient_id == patient_id)
    va_result = await db.execute(va_query)
    va_eligibility = va_result.scalar_one_or_none()

    # Get active medications
    med_query = select(Medication).where(
        Medication.patient_id == patient_id,
        Medication.status == "active"
    ).order_by(Medication.start_date.desc())
    med_result = await db.execute(med_query)
    medications = med_result.scalars().all()

    # Get recent lab results (last 10)
    lab_query = select(LabResult).where(
        LabResult.patient_id == patient_id
    ).order_by(LabResult.result_date.desc()).limit(10)
    lab_result = await db.execute(lab_query)
    labs = lab_result.scalars().all()

    # Get active diagnoses
    dx_query = select(Diagnosis).where(
        Diagnosis.patient_id == patient_id,
        Diagnosis.status == "active"
    ).order_by(Diagnosis.diagnosed_date.desc())
    dx_result = await db.execute(dx_query)
    diagnoses = dx_result.scalars().all()

    # Get recent vitals (last 5)
    vital_query = select(Vital).where(
        Vital.patient_id == patient_id
    ).order_by(Vital.recorded_at.desc()).limit(5)
    vital_result = await db.execute(vital_query)
    vitals = vital_result.scalars().all()

    # Log PHI access
    log_phi_access(
        user_id=user_id,
        action="get_patient_full_info",
        resource="patients",
        patient_id=patient_id,
        success=True
    )

    # Build response
    demographics_dict = to_dict(patient)
    demographics_dict['age'] = calculate_age(patient.date_of_birth)

    # Format medications
    medications_list = []
    for med in medications:
        medications_list.append(MedicationInfo(
            medication_name=med.medication_name,
            dosage=med.dosage,
            frequency=med.frequency,
            status=med.status,
            start_date=med.start_date.isoformat(),
            prescriber=med.prescriber
        ))

    # Format lab results
    labs_list = []
    for lab in labs:
        labs_list.append(LabResultInfo(
            test_name=lab.test_name,
            result_value=lab.result_value,
            unit=lab.unit,
            abnormal_flag=lab.abnormal_flag,
            result_date=lab.result_date.isoformat()
        ))

    # Format diagnoses
    diagnoses_list = []
    for dx in diagnoses:
        diagnoses_list.append(DiagnosisInfo(
            icd10_code=dx.icd10_code,
            description=dx.description,
            diagnosed_date=dx.diagnosed_date.isoformat(),
            status=dx.status
        ))

    # Format vitals
    vitals_list = []
    for vital in vitals:
        bp = None
        if vital.blood_pressure_systolic and vital.blood_pressure_diastolic:
            bp = f"{vital.blood_pressure_systolic}/{vital.blood_pressure_diastolic}"

        vitals_list.append(VitalInfo(
            recorded_at=vital.recorded_at.isoformat(),
            blood_pressure=bp,
            heart_rate=vital.heart_rate,
            temperature=float(vital.temperature) if vital.temperature else None,
            weight_lbs=float(vital.weight_lbs) if vital.weight_lbs else None,
            oxygen_saturation=float(vital.oxygen_saturation) if vital.oxygen_saturation else None
        ))

    # Format VA eligibility
    va_info = None
    if va_eligibility:
        va_info = VAEligibilityInfo(
            primary_eligibility=va_eligibility.primary_eligibility,
            priority_group=va_eligibility.priority_group,
            enrollment_status=va_eligibility.enrollment_status,
            combined_sc_percentage=va_eligibility.combined_sc_percentage
        )

    return PatientFullInfo(
        demographics=PatientDemographics(**demographics_dict),
        va_eligibility=va_info,
        medications=medications_list,
        recent_labs=labs_list,
        diagnoses=diagnoses_list,
        recent_vitals=vitals_list
    )
