"""Wire types for the offline gym mission."""
from typing import Literal

from pydantic import BaseModel, Field


class Revision(BaseModel):
    revision: int = Field(ge=1)


class AutoPermissions(BaseModel):
    model_config = {"extra": "forbid", "strict": True}
    enabled: bool
    allow_gym_cancel: bool
    revision: int = Field(ge=0)
    mission_revision: int | None = Field(default=None, ge=1)


class MailApproval(BaseModel):
    model_config = {"extra": "forbid"}
    revision: int = Field(strict=True, ge=1)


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
    account_id: str | None = None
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


class RecurringCharge(BaseModel):
    merchant: str
    account_id: str
    monthly_cents: int


class ScanOverview(BaseModel):
    enabled: bool
    last_scan_at: str | None
    smol: str
    notte: str
    photon: str
    traceroot: str
    subscriptions: list[RecurringCharge]
    latest_notice: str | None


class SavingsEvent(BaseModel):
    sponsor: Literal["Photon", "OpenAI", "smol Machines", "Notte", "TraceRoot"]
    status: Literal["used", "local", "running", "skipped", "retry"]
    updated_at: str


class SavingsStep(SavingsEvent):
    detail: str


class SavingsRun(BaseModel):
    id: int
    channel: Literal["web", "photon"]
    started_at: str
    finished_at: str | None
    savings_cents: int | None
    steps: list[SavingsStep]
    timeline: list[SavingsEvent] = Field(default_factory=list)


class VendorReference(BaseModel):
    name: str
    url: str


class FreeTrial(BaseModel):
    source_id: str
    merchant: str
    ends_on: str
    monthly_cents: int
    state: Literal["active", "verifying", "paused", "cancelled"]
    receipt: str | None


class Transaction(BaseModel):
    source_id: str
    user_id: str
    account_id: str
    posted_on: str
    merchant: str
    amount_cents: int
    currency: str
    simulation: bool
    example_vendor: VendorReference | None


class TransactionWork(BaseModel):
    source_id: str
    label: str
    state: Literal["working", "waiting"]


class TransactionActivity(BaseModel):
    overview: str | None = None
    items: list[TransactionWork] = Field(default_factory=list)


class VideoFrame(BaseModel):
    id: int
    stamp: str


class BrowserSession(BaseModel):
    id: int
    provider: str
    active: bool
    frames: list[VideoFrame]


class BrowserFrame(BaseModel):
    id: int
    provider: str
    stage: str
    created_at: str


class MoveService(BaseModel):
    merchant: str
    account: str
    kind: Literal["internet", "electricity", "portable", "review"]
    charges: int
    last_amount_cents: int
    last_posted_on: str


MoveStatus = Literal["scanning","needs_city","review","queued","executing","completed","paused","declined","no_services","old_cancelled","enrolling","enrollment_queued"]


class MoveEvent(BaseModel):
    updated_at: str
    status: MoveStatus


class MovePlan(BaseModel):
    estimated_old_monthly_avoided_cents: int | None = None
    plan_number: int | None = None
    timeline: list[MoveEvent] = Field(default_factory=list)
    channel: Literal["web", "photon"] = "web"
    updated_at: str
    city: str | None
    date: str
    status: MoveStatus
    checked: int
    executor: str | None
    services: list[MoveService]


class BoardRequest(BaseModel):
    id: int
    platform: str
    content: str
    received_at: str
    state: Literal["received","routing","processed"]
    workflow: Literal["savings","move","gym"] | None
    workflow_id: int | None = None


class ScannedEntry(BaseModel):
    merchant: str
    posted_on: str
    currency: str
    amount_cents: int
    result: str


class ProviderOperation(BaseModel):
    sponsor: str
    provider: str
    title: str
    detail: str
    stamp: str
    duration_ms: int | None
    previous_ms: int | None
    traced: bool
    ledger: list[ScannedEntry] | None


class RequestDetail(BaseModel):
    includes_gym: bool
    gym_annual_cents: int | None
    delivery: str | None
    photon_inbound_verified: bool
    id: int
    reply: str | None
    operations: list[ProviderOperation]
    savings: SavingsRun | None
    move: MovePlan | None


class Dashboard(BaseModel):
    concert_state: Literal["booked","requested","verifying","cancelled","paused"] = "booked"
    board_requests: list[BoardRequest] = Field(default_factory=list)
    transaction_activity: TransactionActivity = Field(default_factory=TransactionActivity)
    move_plan: MovePlan | None = None
    free_trials: list[FreeTrial] = Field(default_factory=list)
    browser_session: BrowserSession | None = None
    cancellation_frames: list[BrowserFrame] = Field(default_factory=list)
    demo_session: str | None = None
    demo_auto_approve: bool = True
    demo_invitation: Literal["pending", "sending", "accepted", "paused", "unavailable"] | None = None
    savings_run: SavingsRun | None = None
    last_chat_provider: str | None = None
    auto_scan: ScanOverview
    photon_enabled: bool = False
    verified_recovery_cents: int
    estimated_annual_savings_cents: int
    pending_opportunities: int
    potential_rewards_cents: int
    rewards_earned_cents: int
    additional_rewards_earned_cents: int
    missions: list[Mission]


class CashBackBreakdown(BaseModel):
    base_rate_bps: int
    category_rate_bps: int
    category_spend_cents: int


class CardInput(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    product_id: str = Field(min_length=1, max_length=80)
    alias: str = Field(min_length=1, max_length=48)
    is_default: bool = False


class CardEdit(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    alias: str | None = Field(default=None, min_length=1, max_length=48)
    is_default: bool | None = None


class PurchaseInput(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    amount_cents: int = Field(strict=True, gt=0, le=999_999_999_99)
    currency: Literal["USD"]
    category: str | None = Field(default=None, min_length=1, max_length=80)
    merchant: str | None = Field(default=None, min_length=1, max_length=100)
    default_card_id: str | None = Field(default=None, min_length=1, max_length=80)
