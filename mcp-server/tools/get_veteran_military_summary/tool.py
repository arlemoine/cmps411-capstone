"""
Get Veteran Military Service Summary

Complete military history, exposures, and VA eligibility in one view.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from core.db_utils import get_db
from core.models import Patient, MilitaryService, SpecialAuthority, VAEligibility, to_dict
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class MilitaryServiceInfo(BaseModel):
    """Military service period"""
    branch: str
    service_start_date: str
    service_end_date: str | None
    service_type: str
    discharge_type: str | None
    theater: str | None
    combat_exposure: bool
    verified: bool


class ExposureInfo(BaseModel):
    """Special authority exposure"""
    authority_type: str
    exposure_location: str | None
    verified: bool
    status: str


class VAEligibilityInfo(BaseModel):
    """VA eligibility status"""
    priority_group: int | None
    combined_sc_percentage: int
    enrollment_status: str
    primary_eligibility: str


class VeteranMilitarySummary(BaseModel):
    """Complete veteran military summary"""
    patient_id: str
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: str
    military_service: list[MilitaryServiceInfo]
    exposures: list[ExposureInfo]
    va_eligibility: VAEligibilityInfo | None


@router.get("/get_veteran_military_summary/{patient_id}", response_model=VeteranMilitarySummary)
async def get_veteran_military_summary(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Get complete veteran military summary.

    Returns:
    - Patient demographics
    - All military service periods
    - All special authority exposures
    - VA eligibility and priority group

    One-stop view for benefits coordinators.
    """

    # Get patient
    patient_query = select(Patient).where(Patient.id == patient_id)
    patient_result = await db.execute(patient_query)
    patient = patient_result.scalar_one_or_none()

    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Get military service
    service_query = select(MilitaryService).where(MilitaryService.patient_id == patient_id)
    service_result = await db.execute(service_query)
    service_records = service_result.scalars().all()

    # Get exposures
    exposure_query = select(SpecialAuthority).where(SpecialAuthority.patient_id == patient_id)
    exposure_result = await db.execute(exposure_query)
    exposures = exposure_result.scalars().all()

    # Get VA eligibility
    va_query = select(VAEligibility).where(VAEligibility.patient_id == patient_id)
    va_result = await db.execute(va_query)
    va_eligibility = va_result.scalar_one_or_none()

    # Format military service
    service_list = []
    for service in service_records:
        service_list.append(MilitaryServiceInfo(
            branch=service.branch,
            service_start_date=service.service_start_date.isoformat(),
            service_end_date=service.service_end_date.isoformat() if service.service_end_date else None,
            service_type=service.service_type,
            discharge_type=service.discharge_type,
            theater=service.theater,
            combat_exposure=service.combat_exposure,
            verified=service.verified
        ))

    # Format exposures
    exposure_list = []
    for exposure in exposures:
        exposure_list.append(ExposureInfo(
            authority_type=exposure.authority_type,
            exposure_location=exposure.exposure_location,
            verified=exposure.verified,
            status=exposure.status
        ))

    # Format VA eligibility
    va_info = None
    if va_eligibility:
        va_info = VAEligibilityInfo(
            priority_group=va_eligibility.priority_group,
            combined_sc_percentage=va_eligibility.combined_sc_percentage,
            enrollment_status=va_eligibility.enrollment_status,
            primary_eligibility=va_eligibility.primary_eligibility
        )

    log_phi_access(
        user_id=user_id,
        action="get_veteran_military_summary",
        resource="military_service",
        patient_id=patient_id,
        success=True
    )

    return VeteranMilitarySummary(
        patient_id=str(patient.id),
        mrn=patient.mrn,
        first_name=patient.first_name,
        last_name=patient.last_name,
        date_of_birth=patient.date_of_birth.isoformat(),
        military_service=service_list,
        exposures=exposure_list,
        va_eligibility=va_info
    )
