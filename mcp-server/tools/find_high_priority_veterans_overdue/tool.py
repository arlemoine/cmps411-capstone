"""
Find High-Priority Veterans Overdue for Visits

Identify Priority Group 1 veterans who haven't had a visit in the last 6 months.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pydantic import BaseModel
from datetime import datetime, timedelta

from core.db_utils import get_db
from core.models import Patient, VAEligibility, Encounter
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class OverdueVeteranInfo(BaseModel):
    """Overdue veteran information"""
    patient_id: str
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: str
    phone: str | None
    priority_group: int
    combined_sc_percentage: int
    last_visit_date: str | None
    days_since_last_visit: int | None


@router.get("/find_high_priority_veterans_overdue", response_model=list[OverdueVeteranInfo])
async def find_high_priority_veterans_overdue(
    priority_group: int = Query(1, ge=1, le=8, description="Priority group to search (1-8)"),
    months_overdue: int = Query(6, ge=1, le=24, description="Months since last visit"),
    limit: int = Query(50, le=200, description="Max results"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Find high-priority veterans overdue for visits.

    Priority Groups:
    - 1: 50%+ SC or unemployable
    - 2: 30-40% SC
    - 3: POW, Purple Heart, Medal of Honor
    - 4: Aid and Attendance
    - 5: 0% SC, low income
    - 6: Combat veteran, recent discharge
    - 7: High income
    - 8: Very high income

    Returns veterans who haven't had an encounter in X months.
    """

    # Calculate cutoff date
    cutoff_date = datetime.now() - timedelta(days=months_overdue * 30)

    # Subquery to get last encounter date per patient
    last_encounter_subq = (
        select(
            Encounter.patient_id,
            func.max(Encounter.encounter_date).label('last_encounter_date')
        )
        .group_by(Encounter.patient_id)
        .subquery()
    )

    # Main query
    query = (
        select(Patient, VAEligibility, last_encounter_subq.c.last_encounter_date)
        .join(VAEligibility, Patient.id == VAEligibility.patient_id)
        .outerjoin(last_encounter_subq, Patient.id == last_encounter_subq.c.patient_id)
        .where(VAEligibility.priority_group == priority_group)
        .where(
            (last_encounter_subq.c.last_encounter_date < cutoff_date) |
            (last_encounter_subq.c.last_encounter_date == None)
        )
        .order_by(VAEligibility.combined_sc_percentage.desc())
        .limit(limit)
    )

    result = await db.execute(query)
    rows = result.all()

    # Format results
    overdue_veterans = []
    for patient, va_eligibility, last_visit in rows:
        days_since = None
        last_visit_str = None
        if last_visit:
            days_since = (datetime.now() - last_visit).days
            last_visit_str = last_visit.isoformat()

        overdue_veterans.append(OverdueVeteranInfo(
            patient_id=str(patient.id),
            mrn=patient.mrn,
            first_name=patient.first_name,
            last_name=patient.last_name,
            date_of_birth=patient.date_of_birth.isoformat(),
            phone=patient.phone,
            priority_group=va_eligibility.priority_group,
            combined_sc_percentage=va_eligibility.combined_sc_percentage,
            last_visit_date=last_visit_str,
            days_since_last_visit=days_since
        ))

    log_phi_access(
        user_id=user_id,
        action="find_high_priority_veterans_overdue",
        resource="va_eligibility",
        patient_id=None,
        success=True
    )

    return overdue_veterans
