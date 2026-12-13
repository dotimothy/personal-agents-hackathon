"""Wire types for the offline gym mission."""
from typing import Literal

from pydantic import BaseModel, Field


class Revision(BaseModel):
    revision: int = Field(ge=1)


class MessageInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class GymTerms(BaseModel):
    monthly_price_cents: int = Field(strict=True, gt=0)
    fee_cents: int = Field(strict=True, ge=0)
    effective_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class Membership(GymTerms):
    status: Literal["active", "cancelled"]
    confirmation_reference: str | None


class Mission(BaseModel):
    id: str
    user_id: str
    title: str
    category: str
    mission_type: str
    merchant: str
    status: str
    progress: int
    currency: str
    estimated_annual_savings_cents: int
    potential_recovery_cents: int
    verified_recovery_cents: int
    current_action: str
    provider: str
    integration_mode: str
    merchant_environment: str
    animation: str
    authorization_status: str
    authorization_id: str | None
    evidence_ids: list[int]
    attempt_count: int
    next_action_at: str | None
    error: str | None
    revision: int
    created_at: str
    updated_at: str
    terms: GymTerms | None


class Dashboard(BaseModel):
    verified_recovery_cents: int
    estimated_annual_savings_cents: int
    pending_opportunities: int
    missions: list[Mission]
