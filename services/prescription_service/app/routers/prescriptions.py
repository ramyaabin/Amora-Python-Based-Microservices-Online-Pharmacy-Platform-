import logging

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import Prescription, PrescriptionAuditEvent, PrescriptionStatus
from app.schemas import PrescriptionResponse, PrescriptionDetailResponse, ReviewDecisionRequest, LinkOrderRequest
from app.storage import (
    validate_upload,
    scan_upload,
    generate_secure_filename,
    save_file,
    read_file,
    delete_file,
    UploadValidationError,
)
from shared.authentication import get_current_user, require_roles, Role, CurrentUser
from shared.events import publish_event
from shared.utilities import get_correlation_id

router = APIRouter(prefix="/api/v1/prescriptions", tags=["prescriptions"])
logger = logging.getLogger("prescription_service")

_CONTENT_TYPE_BY_EXT = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".png": "image/png"}


async def _add_audit(db: AsyncSession, prescription_id: str, action: str, actor_user_id: str, notes: str | None = None):
    db.add(PrescriptionAuditEvent(prescription_id=prescription_id, action=action, actor_user_id=actor_user_id, notes=notes))


async def _load_owned(db: AsyncSession, prescription_id: str, user_id: str) -> Prescription:
    stmt = (
        select(Prescription)
        .options(selectinload(Prescription.audit_events))
        .where(Prescription.id == prescription_id, Prescription.user_id == user_id)
    )
    prescription = (await db.execute(stmt)).scalar_one_or_none()
    if not prescription:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")
    return prescription


async def _load_any(db: AsyncSession, prescription_id: str) -> Prescription:
    stmt = select(Prescription).options(selectinload(Prescription.audit_events)).where(Prescription.id == prescription_id)
    prescription = (await db.execute(stmt)).scalar_one_or_none()
    if not prescription:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")
    return prescription


@router.post("/upload", response_model=PrescriptionResponse, status_code=status.HTTP_201_CREATED)
async def upload_prescription(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    content = await file.read()
    try:
        extension = validate_upload(file.content_type or "", len(content))
    except UploadValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not scan_upload(content):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="File failed malware scan")

    stored_filename = generate_secure_filename(extension)
    save_file(stored_filename, content)

    prescription = Prescription(
        user_id=current.id,
        status=PrescriptionStatus.PENDING_REVIEW,
        stored_filename=stored_filename,
        original_content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(content),
    )
    db.add(prescription)
    await db.flush()
    await _add_audit(db, prescription.id, "UPLOADED", current.id)
    await db.commit()
    await db.refresh(prescription)

    try:
        await publish_event(
            "prescription.uploaded",
            {"prescription_id": prescription.id, "user_id": current.id},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish prescription.uploaded event")

    return prescription


@router.get("/mine", response_model=list[PrescriptionResponse])
async def list_my_prescriptions(db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    stmt = select(Prescription).where(Prescription.user_id == current.id).order_by(Prescription.created_at.desc())
    return (await db.execute(stmt)).scalars().all()


@router.get("/{prescription_id}", response_model=PrescriptionDetailResponse)
async def get_prescription(
    prescription_id: str, db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)
):
    # Owners can view their own; pharmacists/admins can view any (for review).
    if current.role in (Role.PHARMACIST, Role.ADMIN):
        prescription = await _load_any(db, prescription_id)
    else:
        prescription = await _load_owned(db, prescription_id, current.id)
    return prescription


@router.get("/{prescription_id}/download")
async def download_prescription(
    prescription_id: str, db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)
):
    """Streams the file back only to its owner or a pharmacist/admin. Never
    served from a public path - this endpoint is the only access route."""
    if current.role in (Role.PHARMACIST, Role.ADMIN):
        prescription = await _load_any(db, prescription_id)
    else:
        prescription = await _load_owned(db, prescription_id, current.id)

    try:
        content = read_file(prescription.stored_filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found in storage") from exc

    return Response(content=content, media_type=prescription.original_content_type)


@router.post("/{prescription_id}/link-order", response_model=PrescriptionResponse)
async def link_order(
    prescription_id: str,
    payload: LinkOrderRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    """Called by Order Service (forwarding the customer's token) to associate
    an uploaded prescription with the order that needs it reviewed."""
    prescription = await _load_owned(db, prescription_id, current.id)
    prescription.order_id = payload.order_id
    await _add_audit(db, prescription.id, "LINKED_TO_ORDER", current.id, notes=f"order_id={payload.order_id}")
    await db.commit()
    await db.refresh(prescription)
    return prescription


# --- Pharmacist review workflow ---------------------------------------------
# Every action below requires PHARMACIST or ADMIN and appends an audit event.
# Approval/rejection is ALWAYS a manual human decision - nothing here is
# automated or AI-assisted, per the project's non-negotiable requirement.

@router.get("", response_model=list[PrescriptionResponse])
async def list_review_queue(
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(require_roles(Role.PHARMACIST, Role.ADMIN)),
):
    stmt = (
        select(Prescription)
        .where(Prescription.status.in_([PrescriptionStatus.PENDING_REVIEW, PrescriptionStatus.UNDER_REVIEW]))
        .order_by(Prescription.created_at.asc())
    )
    return (await db.execute(stmt)).scalars().all()


@router.post("/{prescription_id}/start-review", response_model=PrescriptionResponse)
async def start_review(
    prescription_id: str,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(require_roles(Role.PHARMACIST, Role.ADMIN)),
):
    prescription = await _load_any(db, prescription_id)
    if prescription.status != PrescriptionStatus.PENDING_REVIEW:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot start review from status {prescription.status.value}")
    prescription.status = PrescriptionStatus.UNDER_REVIEW
    prescription.reviewed_by_user_id = current.id
    await _add_audit(db, prescription.id, "REVIEW_STARTED", current.id)
    await db.commit()
    await db.refresh(prescription)
    return prescription


async def _finalize_review(
    db: AsyncSession, prescription: Prescription, new_status: PrescriptionStatus, action: str,
    current: CurrentUser, notes: str | None,
) -> Prescription:
    from datetime import datetime, timezone

    if prescription.status not in (PrescriptionStatus.PENDING_REVIEW, PrescriptionStatus.UNDER_REVIEW):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot decide from status {prescription.status.value}")

    prescription.status = new_status
    prescription.pharmacist_notes = notes
    prescription.reviewed_by_user_id = current.id
    prescription.reviewed_at = datetime.now(timezone.utc)
    await _add_audit(db, prescription.id, action, current.id, notes=notes)
    await db.commit()
    await db.refresh(prescription)
    return prescription


@router.post("/{prescription_id}/approve", response_model=PrescriptionResponse)
async def approve(
    prescription_id: str,
    payload: ReviewDecisionRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(require_roles(Role.PHARMACIST, Role.ADMIN)),
):
    prescription = await _load_any(db, prescription_id)
    prescription = await _finalize_review(db, prescription, PrescriptionStatus.APPROVED, "APPROVED", current, payload.notes)
    try:
        await publish_event(
            "prescription.approved",
            {"prescription_id": prescription.id, "user_id": prescription.user_id, "order_id": prescription.order_id},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish prescription.approved event")
    return prescription


@router.post("/{prescription_id}/reject", response_model=PrescriptionResponse)
async def reject(
    prescription_id: str,
    payload: ReviewDecisionRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(require_roles(Role.PHARMACIST, Role.ADMIN)),
):
    prescription = await _load_any(db, prescription_id)
    prescription = await _finalize_review(db, prescription, PrescriptionStatus.REJECTED, "REJECTED", current, payload.notes)
    try:
        await publish_event(
            "prescription.rejected",
            {"prescription_id": prescription.id, "user_id": prescription.user_id, "order_id": prescription.order_id, "reason": payload.notes},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish prescription.rejected event")
    return prescription


@router.post("/{prescription_id}/request-clarification", response_model=PrescriptionResponse)
async def request_clarification(
    prescription_id: str,
    payload: ReviewDecisionRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(require_roles(Role.PHARMACIST, Role.ADMIN)),
):
    prescription = await _load_any(db, prescription_id)
    prescription = await _finalize_review(
        db, prescription, PrescriptionStatus.REQUIRES_CLARIFICATION, "CLARIFICATION_REQUESTED", current, payload.notes
    )
    try:
        await publish_event(
            "prescription.clarification_requested",
            {"prescription_id": prescription.id, "user_id": prescription.user_id, "order_id": prescription.order_id, "notes": payload.notes},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish prescription.clarification_requested event")
    return prescription
