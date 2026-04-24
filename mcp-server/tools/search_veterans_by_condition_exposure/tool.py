"""
Search Veterans by Condition and Exposure

Find veterans with specific diagnoses AND specific exposures (e.g., burn pit + respiratory conditions).
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from core.db_utils import get_db
from core.models import Patient, Diagnosis, SpecialAuthority
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class VeteranConditionExposureMatch(BaseModel):
    """Veteran matching both condition and exposure criteria"""
    patient_id: str
    mrn: str
    first_name: str
    last_name: str
    phone: str | None
    email: str | None
    diagnosis_icd10: str
    diagnosis_description: str | None
    exposure_type: str
    exposure_location: str | None


@router.get("/search_veterans_by_condition_exposure", response_model=list[VeteranConditionExposureMatch])
async def search_veterans_by_condition_exposure(
    exposure_type: str = Query(..., description="TOXIC_AIRBORNE_HAZARDS, AGENT_ORANGE, etc."),
    icd10_prefix: str = Query(..., description="ICD-10 prefix (e.g., 'J' for respiratory, 'E11' for diabetes)"),
    active_diagnosis_only: bool = Query(True, description="Only include active diagnoses"),
    limit: int = Query(100, le=200, description="Max results"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Search for veterans who have BOTH:
    1. A specific exposure type
    2. A diagnosis matching the ICD-10 pattern

    Examples:
    - Burn pit veterans with respiratory conditions: exposure=TOXIC_AIRBORNE_HAZARDS, icd10_prefix=J
    - Agent Orange veterans with diabetes: exposure=AGENT_ORANGE, icd10_prefix=E11
    - Camp Lejeune veterans with cancer: exposure=CAMP_LEJEUNE, icd10_prefix=C

    Useful for PACT Act outreach and targeted benefits coordination.
    """

    # Build query joining all three tables
    query = (
        select(Patient, Diagnosis, SpecialAuthority)
        .join(Diagnosis, Patient.id == Diagnosis.patient_id)
        .join(SpecialAuthority, Patient.id == SpecialAuthority.patient_id)
        .where(SpecialAuthority.authority_type == exposure_type.upper())
        .where(Diagnosis.icd10_code.like(f"{icd10_prefix}%"))
    )

    if active_diagnosis_only:
        query = query.where(Diagnosis.status.in_(['active', 'chronic']))

    query = query.limit(limit)

    result = await db.execute(query)
    rows = result.all()

    # Format results
    matches = []
    for patient, diagnosis, exposure in rows:
        matches.append(VeteranConditionExposureMatch(
            patient_id=str(patient.id),
            mrn=patient.mrn,
            first_name=patient.first_name,
            last_name=patient.last_name,
            phone=patient.phone,
            email=patient.email,
            diagnosis_icd10=diagnosis.icd10_code,
            diagnosis_description=diagnosis.description,
            exposure_type=exposure.authority_type,
            exposure_location=exposure.exposure_location
        ))

    log_phi_access(
        user_id=user_id,
        action="search_veterans_by_condition_exposure",
        resource="diagnoses",
        patient_id=None,
        success=True
    )

    return matches
