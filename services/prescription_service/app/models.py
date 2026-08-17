import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import String, DateTime, Enum as SAEnum, Text, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class PrescriptionStatus(str, PyEnum):
    UPLOADED = "UPLOADED"
    PENDING_REVIEW = "PENDING_REVIEW"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REQUIRES_CLARIFICATION = "REQUIRES_CLARIFICATION"
    EXPIRED = "EXPIRED"


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # owning user id comes from the validated JWT - never trust a client-supplied id
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    # order_id is a plain value reference (no cross-service FK); set once the
    # customer checks out with rx-required items attached to this prescription.
    order_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    status: Mapped[PrescriptionStatus] = mapped_column(
        SAEnum(PrescriptionStatus), default=PrescriptionStatus.UPLOADED, nullable=False
    )
    # Files are stored on a private volume (see app/storage.py), never under a
    # public /media/ path. We store only the generated secure filename + the
    # original content-type, never a browser-supplied path.
    stored_filename: Mapped[str] = mapped_column(String, nullable=False)
    original_content_type: Mapped[str] = mapped_column(String, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    pharmacist_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(String, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    audit_events: Mapped[list["PrescriptionAuditEvent"]] = relationship(
        back_populates="prescription", cascade="all, delete-orphan", order_by="PrescriptionAuditEvent.created_at"
    )


class PrescriptionAuditEvent(Base):
    """Immutable audit trail: every state transition and pharmacist action
    appends a row here rather than overwriting history."""

    __tablename__ = "prescription_audit_events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    prescription_id: Mapped[str] = mapped_column(String, ForeignKey("prescriptions.id"), nullable=False)
    action: Mapped[str] = mapped_column(String, nullable=False)  # e.g. "UPLOADED", "APPROVED", "REJECTED"
    actor_user_id: Mapped[str] = mapped_column(String, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    prescription: Mapped["Prescription"] = relationship(back_populates="audit_events")
