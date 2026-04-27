"""
Get SC-Related Clinical Reminders

Get overdue clinical reminders for service-connected conditions.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from datetime import datetime, date

from core.db_utils import get_db
from core.models import ClinicalReminder, Patient, RatedDisability
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class SCReminderInfo(BaseModel):
    """SC-related clinical reminder"""
    reminder_id: str
    patient_id: str
    patient_name: str
    mrn: str
    phone: str | None
    reminder_name: str
    reminder_type: str
    due_date: str
    days_overdue: int
    status: str
    sc_disability_vba_code: str | None
    sc_disability_description: str | None


@router.get("/get_sc_clinical_reminders", response_model=list[SCReminderInfo])
async def get_sc_clinical_reminders(
    status: str = Query("OVERDUE", description="DUE, OVERDUE, COMPLETED"),
    sc_related_only: bool = Query(True, description="Only SC-related reminders"),
    limit: int = Query(100, le=200, description="Max results"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Get clinical reminders for service-connected condition follow-up.

    Status options:
    - DUE: Due now
    - OVERDUE: Past due date
    - COMPLETED: Already completed
    - DEFERRED: Deferred by provider

    Returns SC-related reminders with patient contact info for outreach.
    """

    query = (
        select(ClinicalReminder, Patient, RatedDisability)
        .join(Patient, ClinicalReminder.patient_id == Patient.id)
        .outerjoin(RatedDisability, ClinicalReminder.sc_disability_id == RatedDisability.id)
        .where(ClinicalReminder.status == status)
    )

    if sc_related_only:
        query = query.where(ClinicalReminder.sc_related == True)

    query = query.order_by(ClinicalReminder.due_date.asc()).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    # Format results
    reminders = []
    today = date.today()

    for reminder, patient, disability in rows:
        days_overdue = 0
        if reminder.due_date:
            days_overdue = (today - reminder.due_date).days

        reminders.append(SCReminderInfo(
            reminder_id=str(reminder.id),
            patient_id=str(reminder.patient_id),
            patient_name=f"{patient.first_name} {patient.last_name}",
            mrn=patient.mrn,
            phone=patient.phone,
            reminder_name=reminder.reminder_name,
            reminder_type=reminder.reminder_type,
            due_date=reminder.due_date.isoformat() if reminder.due_date else None,
            days_overdue=days_overdue,
            status=reminder.status,
            sc_disability_vba_code=disability.vba_code if disability else None,
            sc_disability_description=disability.description if disability else None
        ))

    log_phi_access(
        user_id=user_id,
        action="get_sc_clinical_reminders",
        resource="clinical_reminders",
        patient_id=None,
        success=True
    )

    return reminders
