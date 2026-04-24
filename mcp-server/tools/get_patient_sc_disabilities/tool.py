"""
Get Patient Service-Connected Disabilities

Retrieve all rated disabilities for a veteran patient with ratings and connection type.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from core.db_utils import get_db
from core.models import RatedDisability, VAEligibility, to_dict
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class DisabilityInfo(BaseModel):
    """Service-connected disability information"""
    id: str
    vba_code: str
    description: str | None
    rating_percentage: int
    effective_date: str
    connection_type: str
    presumptive_basis: str | None
    status: str


class SCDisabilitySummary(BaseModel):
    """Complete SC disability summary"""
    patient_id: str
    combined_sc_percentage: int
    priority_group: int | None
    disabilities: list[DisabilityInfo]
    total_disabilities: int


@router.get("/get_patient_sc_disabilities/{patient_id}", response_model=SCDisabilitySummary)
async def get_patient_sc_disabilities(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Get all service-connected disabilities for a patient.

    Returns:
    - Combined SC percentage
    - Priority group
    - List of all rated disabilities with ratings
    - Connection types (DIRECT, PRESUMPTIVE, SECONDARY)
    """

    # Get VA eligibility for combined rating
    va_query = select(VAEligibility).where(VAEligibility.patient_id == patient_id)
    va_result = await db.execute(va_query)
    va_eligibility = va_result.scalar_one_or_none()

    if not va_eligibility:
        raise HTTPException(status_code=404, detail="Patient is not a veteran or has no VA eligibility record")

    # Get all rated disabilities
    disabilities_query = (
        select(RatedDisability)
        .where(RatedDisability.patient_id == patient_id)
        .order_by(RatedDisability.rating_percentage.desc())
    )
    disabilities_result = await db.execute(disabilities_query)
    disabilities = disabilities_result.scalars().all()

    # Format disabilities
    disabilities_list = []
    for disability in disabilities:
        disabilities_list.append(DisabilityInfo(
            id=str(disability.id),
            vba_code=disability.vba_code,
            description=disability.description,
            rating_percentage=disability.rating_percentage,
            effective_date=disability.effective_date.isoformat(),
            connection_type=disability.connection_type,
            presumptive_basis=disability.presumptive_basis,
            status=disability.status
        ))

    log_phi_access(
        user_id=user_id,
        action="get_patient_sc_disabilities",
        resource="rated_disabilities",
        patient_id=patient_id,
        success=True
    )

    return SCDisabilitySummary(
        patient_id=patient_id,
        combined_sc_percentage=va_eligibility.combined_sc_percentage,
        priority_group=va_eligibility.priority_group,
        disabilities=disabilities_list,
        total_disabilities=len(disabilities_list)
    )
