"""
Check Presumptive Condition Eligibility

Check if a patient's diagnosis qualifies as presumptive service-connected based on their exposures.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from pydantic import BaseModel

from core.db_utils import get_db
from core.models import Patient, SpecialAuthority, PresumptiveCondition, Diagnosis
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class PresumptiveMatch(BaseModel):
    """Matched presumptive condition"""
    condition_name: str
    exposure_type: str
    icd10_codes: str
    cfr_citation: str | None
    service_location: str | None
    patient_has_exposure: bool
    patient_diagnosis: str | None


@router.get("/check_presumptive_eligibility/{patient_id}", response_model=list[PresumptiveMatch])
async def check_presumptive_eligibility(
    patient_id: str,
    icd10_code: str | None = None,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Check if patient's diagnoses qualify for presumptive service connection.

    If icd10_code is provided, checks only that diagnosis.
    Otherwise, checks all active diagnoses for the patient.

    Returns matches where:
    1. Patient has the diagnosis (ICD-10 code)
    2. Patient has the required exposure type
    3. Condition is in the presumptive conditions reference table
    """

    # Get patient's exposures
    exposures_query = select(SpecialAuthority).where(
        SpecialAuthority.patient_id == patient_id,
        SpecialAuthority.status == "ACTIVE"
    )
    exposures_result = await db.execute(exposures_query)
    exposures = exposures_result.scalars().all()

    if not exposures:
        return []

    exposure_types = [exp.authority_type for exp in exposures]

    # Get patient's diagnoses
    if icd10_code:
        diagnoses_query = select(Diagnosis).where(
            Diagnosis.patient_id == patient_id,
            Diagnosis.icd10_code == icd10_code,
            Diagnosis.status.in_(['active', 'chronic'])
        )
    else:
        diagnoses_query = select(Diagnosis).where(
            Diagnosis.patient_id == patient_id,
            Diagnosis.status.in_(['active', 'chronic'])
        )

    diagnoses_result = await db.execute(diagnoses_query)
    diagnoses = diagnoses_result.scalars().all()

    if not diagnoses:
        return []

    # Get presumptive conditions for patient's exposure types
    presumptive_query = select(PresumptiveCondition).where(
        PresumptiveCondition.exposure_type.in_(exposure_types)
    )
    presumptive_result = await db.execute(presumptive_query)
    presumptive_conditions = presumptive_result.scalars().all()

    # Match diagnoses to presumptive conditions
    matches = []
    for presumptive in presumptive_conditions:
        # Parse ICD-10 codes (stored as text array in database)
        if not presumptive.icd10_codes:
            continue

        # Simple check if any patient diagnosis matches presumptive condition
        for diagnosis in diagnoses:
            # Check if diagnosis ICD-10 is in presumptive condition's codes
            if diagnosis.icd10_code in presumptive.icd10_codes:
                matches.append(PresumptiveMatch(
                    condition_name=presumptive.condition_name,
                    exposure_type=presumptive.exposure_type,
                    icd10_codes=presumptive.icd10_codes,
                    cfr_citation=presumptive.cfr_citation,
                    service_location=presumptive.service_location,
                    patient_has_exposure=True,
                    patient_diagnosis=f"{diagnosis.icd10_code} - {diagnosis.description}"
                ))

    log_phi_access(
        user_id=user_id,
        action="check_presumptive_eligibility",
        resource="presumptive_conditions",
        patient_id=patient_id,
        success=True
    )

    return matches
