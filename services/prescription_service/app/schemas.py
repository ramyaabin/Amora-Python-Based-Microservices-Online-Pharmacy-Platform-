from datetime import datetime

from pydantic import BaseModel


class PrescriptionAuditEventResponse(BaseModel):
    id: str
    action: str
    actor_user_id: str
    notes: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class PrescriptionResponse(BaseModel):
    id: str
    user_id: str
    order_id: str | None
    status: str
    original_content_type: str
    file_size_bytes: int
    pharmacist_notes: str | None
    reviewed_by_user_id: str | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PrescriptionDetailResponse(PrescriptionResponse):
    audit_events: list[PrescriptionAuditEventResponse]


class ReviewDecisionRequest(BaseModel):
    notes: str | None = None


class LinkOrderRequest(BaseModel):
    order_id: str
