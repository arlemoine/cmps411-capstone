"""
Search Veterans by Exposure Type

Find veterans with specific exposure types (Agent Orange, burn pits, Camp Lejeune, etc.)
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from pydantic import BaseModel

from core.db_utils import get_db
from core.models import Patient, MilitaryService, SpecialAuthority, to_dict
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class VeteranExposureInfo(BaseModel):
    """Veteran with exposure information"""
    patient_id: str
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: str
    branch: str
    theater: str | None
    exposure_type: str
    exposure_location: str | None
    exposure_start_date: str | None
    exposure_end_date: str | None
    verified: bool
    status: str


@router.get("/search_veterans_by_exposure", response_model=list[VeteranExposureInfo])
async def search_veterans_by_exposure(
    exposure_type: str = Query(..., description="AGENT_ORANGE, TOXIC_AIRBORNE_HAZARDS, CAMP_LEJEUNE, etc."),
    verified_only: bool = Query(False, description="Only return verified exposures"),
    limit: int = Query(50, le=200, description="Max results to return"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Search for veterans by exposure type.

    Exposure types:
    - AGENT_ORANGE
    - TOXIC_AIRBORNE_HAZARDS (burn pits)
    - CAMP_LEJEUNE
    - IONIZING_RADIATION
    - COMBAT_VETERAN
    - POW
    - MST

    Returns patient demographics, military service, and exposure details.
    """

    # Build query
    query = (
        select(Patient, MilitaryService, SpecialAuthority)
        .join(MilitaryService, Patient.id == MilitaryService.patient_id)
        .join(SpecialAuthority, Patient.id == SpecialAuthority.patient_id)
        .where(SpecialAuthority.authority_type == exposure_type.upper())
    )

    if verified_only:
        query = query.where(SpecialAuthority.verified == True)

    query = query.limit(limit)

    result = await db.execute(query)
    rows = result.all()

    # Format results
    veterans = []
    for patient, military_service, special_authority in rows:
        veterans.append(VeteranExposureInfo(
            patient_id=str(patient.id),
            mrn=patient.mrn,
            first_name=patient.first_name,
            last_name=patient.last_name,
            date_of_birth=patient.date_of_birth.isoformat(),
            branch=military_service.branch,
            theater=military_service.theater,
            exposure_type=special_authority.authority_type,
            exposure_location=special_authority.exposure_location,
            exposure_start_date=special_authority.exposure_start_date.isoformat() if special_authority.exposure_start_date else None,
            exposure_end_date=special_authority.exposure_end_date.isoformat() if special_authority.exposure_end_date else None,
            verified=special_authority.verified,
            status=special_authority.status
        ))

    log_phi_access(
        user_id=user_id,
        action="search_veterans_by_exposure",
        resource="special_authorities",
        patient_id=None,
        success=True
    )

    return veterans
