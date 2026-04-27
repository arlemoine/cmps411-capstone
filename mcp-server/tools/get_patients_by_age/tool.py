"""
Get Patients by Age Tool

Allows filtering patients by age range.
Useful for finding patients in specific age groups.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, extract
from typing import List
from pydantic import BaseModel
from datetime import date, datetime

from core.db_utils import get_db
from core.models import Patient, Diagnosis, to_dict
from core.audit import log_phi_access
from core.auth import get_current_user_id

# Create FastAPI router
router = APIRouter()


# ============================================================
# Response Models
# ============================================================

class PatientBasicInfo(BaseModel):
    """Basic patient information with calculated age"""
    id: str
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: str
    age: int
    gender: str | None
    phone: str | None
    address_city: str | None
    address_state: str | None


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

@router.get("/get_patients_by_age", response_model=List[PatientBasicInfo])
async def get_patients_by_age(
    min_age: int = Query(0, description="Minimum age (inclusive)"),
    max_age: int = Query(150, description="Maximum age (inclusive)"),
    gender: str | None = Query(None, description="Filter by gender (Male/Female)"),
    state: str | None = Query(None, description="Filter by state (e.g., MA, CA)"),
    limit: int = Query(50, le=200, description="Maximum results (max 200)"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Get list of patients filtered by age range.

    Parameters:
    - min_age: Minimum age (default: 0)
    - max_age: Maximum age (default: 150)
    - gender: Optional - filter by gender
    - state: Optional - filter by state
    - limit: Maximum number of results (default 50, max 200)

    Examples:
    - `/tools/get_patients_by_age?min_age=30` - All patients 30 and older
    - `/tools/get_patients_by_age?min_age=30&max_age=50` - Patients between 30-50
    - `/tools/get_patients_by_age?min_age=65&gender=Male` - Male patients 65+
    """

    # Calculate date range based on age
    today = date.today()
    max_birth_date = date(today.year - min_age, today.month, today.day)
    min_birth_date = date(today.year - max_age - 1, today.month, today.day)

    # Build query
    query = select(Patient).where(
        and_(
            Patient.date_of_birth <= max_birth_date,
            Patient.date_of_birth >= min_birth_date
        )
    )

    # Apply optional filters
    if gender:
        query = query.where(Patient.gender == gender)

    if state:
        query = query.where(Patient.address_state == state)

    # Order by date of birth (oldest first) and limit
    query = query.order_by(Patient.date_of_birth.asc()).limit(limit)

    # Execute query
    result = await db.execute(query)
    patients = result.scalars().all()

    # Log PHI access
    log_phi_access(
        user_id=user_id,
        action="get_patients_by_age",
        resource="patients",
        success=True
    )

    # Convert to response format with calculated age
    response = []
    for patient in patients:
        patient_dict = to_dict(patient)
        patient_dict['age'] = calculate_age(patient.date_of_birth)
        response.append(PatientBasicInfo(**patient_dict))

    return response


@router.get("/search_patients", response_model=List[PatientBasicInfo])
async def search_patients(
    q: str = Query(..., min_length=1, description="Search query (name or MRN)"),
    condition: str | None = Query(None, description="Filter by medical condition/diagnosis (e.g., 'diabetes', 'hypertension')"),
    limit: int = Query(20, le=50, description="Maximum results (max 50)"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Search patients by name or MRN (partial match), optionally filtered by medical condition.

    Parameters:
    - q: Search query (first name, last name, or MRN)
    - condition: Optional filter by diagnosis (partial match on description or ICD-10 code)
    - limit: Maximum number of results (default 20, max 50)

    Examples:
    - `/tools/search_patients?q=john` - Search by name
    - `/tools/search_patients?q=MRN-123` - Search by MRN
    - `/tools/search_patients?q=david&condition=diabetes` - Search for David with diabetes
    - `/tools/search_patients?q=smith&condition=hypertension` - Search for Smith with hypertension
    """
    # Base query
    query = select(Patient).where(
        Patient.first_name.ilike(f"%{q}%")
        | Patient.last_name.ilike(f"%{q}%")
        | Patient.mrn.ilike(f"%{q}%")
    )

    # If condition filter is provided, join to diagnoses and filter
    if condition:
        query = query.join(Diagnosis, Patient.id == Diagnosis.patient_id).where(
            (Diagnosis.description.ilike(f"%{condition}%")) |
            (Diagnosis.icd10_code.ilike(f"%{condition}%"))
        ).distinct()

    query = query.order_by(Patient.last_name, Patient.first_name).limit(limit)

    result = await db.execute(query)
    patients = result.scalars().all()

    log_phi_access(
        user_id=user_id,
        action="search_patients",
        resource="patients",
        success=True
    )

    response = []
    for patient in patients:
        patient_dict = to_dict(patient)
        patient_dict['age'] = calculate_age(patient.date_of_birth)
        response.append(PatientBasicInfo(**patient_dict))

    return response


@router.get("/get_all_patients", response_model=List[PatientBasicInfo])
async def get_all_patients(
    limit: int = Query(50, le=200, description="Maximum results (max 200)"),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user_id)
):
    """
    Get all patients (simple list).

    Parameters:
    - limit: Maximum number of results (default 50, max 200)

    Example:
    - `/tools/get_all_patients?limit=10` - Get first 10 patients
    """

    # Build query
    query = select(Patient).order_by(Patient.last_name, Patient.first_name).limit(limit)

    # Execute query
    result = await db.execute(query)
    patients = result.scalars().all()

    # Log PHI access
    log_phi_access(
        user_id=user_id,
        action="get_all_patients",
        resource="patients",
        success=True
    )

    # Convert to response format with calculated age
    response = []
    for patient in patients:
        patient_dict = to_dict(patient)
        patient_dict['age'] = calculate_age(patient.date_of_birth)
        response.append(PatientBasicInfo(**patient_dict))

    return response
