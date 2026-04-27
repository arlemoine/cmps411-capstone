"""
Get Service Connection Determination Queue

Get encounters pending review for service connection determination.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from core.db_utils import get_db
from core.models import ServiceConnectionDetermination, Encounter, Patient
from core.audit import log_phi_access
from core.auth import get_current_user_id

router = APIRouter()


class SCDeterminationQueueItem(BaseModel):
    """SC determination pending review"""
    determination_id: str
    encounter_id: str
    patient_id: str
    patient_name: str
    mrn: str
    encounter_date: str
    chief_complaint: str | None
    ai_recommended_sc_related: bool | None
    ai_confidence_score: float | None
    related_to_sc_disability: bool | None
    related_to_agent_orange: bool | None
    related_to_toxic_airborne_hazards: bool | None
    review_status: str
    documenting_provider: str | None


@router.get("/get_sc_determination_queue", response_model=list[SCDeterminationQueueItem])
async def get_sc_determination_queue(
    review_status: str = Query("PENDING", description="PENDING, APPROVED, REJECTED, NEEDS_CORRECTION"),
    min_confidence: float = Query(0.0, ge=0.0, le=1.0, description="Minimum AI confidence score"),
    max_confidence: float = Query(1.0, ge=0.0, le=1.0, description="Maximum AI confidence score"),
    limit: int = Query(50, le=200, description="Max results"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Get service connection determinations pending review.

    Useful for:
    - Finding encounters that need provider review
    - Identifying low-confidence AI recommendations
    - Quality assurance workflow

    Filter by:
    - Review status (PENDING, APPROVED, etc.)
    - AI confidence score range
    """

    query = (
        select(ServiceConnectionDetermination, Encounter, Patient)
        .join(Encounter, ServiceConnectionDetermination.encounter_id == Encounter.id)
        .join(Patient, ServiceConnectionDetermination.patient_id == Patient.id)
        .where(ServiceConnectionDetermination.review_status == review_status)
    )

    # Filter by confidence score if AI recommendation exists
    if min_confidence > 0.0 or max_confidence < 1.0:
        query = query.where(
            ServiceConnectionDetermination.ai_confidence_score.between(min_confidence, max_confidence)
        )

    query = query.order_by(ServiceConnectionDetermination.ai_confidence_score.asc()).limit(limit)

    result = await db.execute(query)
    rows = result.all()

    # Format results
    queue_items = []
    for determination, encounter, patient in rows:
        queue_items.append(SCDeterminationQueueItem(
            determination_id=str(determination.id),
            encounter_id=str(determination.encounter_id),
            patient_id=str(determination.patient_id),
            patient_name=f"{patient.first_name} {patient.last_name}",
            mrn=patient.mrn,
            encounter_date=encounter.encounter_date.isoformat(),
            chief_complaint=encounter.chief_complaint,
            ai_recommended_sc_related=determination.ai_recommended_sc_related,
            ai_confidence_score=float(determination.ai_confidence_score) if determination.ai_confidence_score else None,
            related_to_sc_disability=determination.related_to_sc_disability,
            related_to_agent_orange=determination.related_to_agent_orange,
            related_to_toxic_airborne_hazards=determination.related_to_toxic_airborne_hazards,
            review_status=determination.review_status,
            documenting_provider=determination.documenting_provider
        ))

    log_phi_access(
        user_id=user_id,
        action="get_sc_determination_queue",
        resource="service_connection_determinations",
        patient_id=None,
        success=True
    )

    return queue_items
