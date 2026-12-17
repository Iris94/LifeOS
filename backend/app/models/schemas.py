from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.core.domains import Domain
from app.models.agent_run import RunStatus


def _non_empty(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Must not be empty")
    return cleaned


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    base_url: HttpUrl
    # Write-only: encrypted before storage, never returned in responses.
    api_key: str = Field(min_length=1)
    default_model: str = Field(min_length=1, max_length=200)
    is_active: bool = True

    # A key pasted with a stray space or newline is an invalid HTTP header.
    @field_validator("name", "api_key", "default_model", mode="before")
    @classmethod
    def _clean_required_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("base_url", mode="before")
    @classmethod
    def _trim_base_url(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    base_url: HttpUrl | None = None
    # None means "keep the stored key"; a value rotates it.
    api_key: str | None = Field(default=None, min_length=1)
    default_model: str | None = Field(default=None, min_length=1, max_length=200)
    is_active: bool | None = None

    @field_validator("name", "api_key", "default_model", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("base_url", mode="before")
    @classmethod
    def _trim_base_url(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value


class ProviderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    base_url: str
    default_model: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TestConnectionResponse(BaseModel):
    ok: bool
    provider_id: UUID
    model: str
    latency_ms: int | None = None
    error: str | None = None


class AgentCreate(BaseModel):
    # The slug is made by the server from the name; role is always "worker"
    # (an orchestrator cannot be created through the API).
    name: str = Field(min_length=1, max_length=200)
    domain: Domain
    instructions: str = Field(min_length=1, max_length=20000)
    provider_id: UUID | None = None
    model_override: str | None = Field(default=None, max_length=200)

    @field_validator("name", "instructions", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("model_override", mode="before")
    @classmethod
    def _clean_model_override(cls, value: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value


class AgentUpdate(BaseModel):
    # slug is the lookup key and cannot be changed through PATCH.
    name: str | None = Field(default=None, min_length=1, max_length=200)
    domain: Domain | None = None
    instructions: str | None = Field(default=None, min_length=1, max_length=20000)
    provider_id: UUID | None = None
    model_override: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None

    @field_validator("name", "instructions", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("model_override", mode="before")
    @classmethod
    def _clean_model_override(cls, value: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    name: str
    role: str
    domain: str | None
    instructions: str | None
    md_spec_path: str | None
    provider_id: UUID | None
    model_override: str | None
    allowed_tools: list[str]
    cron_schedule: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DomainResponse(BaseModel):
    key: str
    label: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    # Deprecated: chat context is topical (memory + domain documents),
    # not route-based. Accepted and ignored so older clients keep working.
    current_route: str = Field(default="", max_length=500)

    @field_validator("message", mode="before")
    @classmethod
    def _clean_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value


class ChatResponse(BaseModel):
    reply: str
    agent: str


class AgentRunRequest(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)


class AgentRunResponse(BaseModel):
    run_id: UUID
    agent_slug: str
    status: RunStatus
    output: dict[str, Any] | None = None
    error: str | None = None


# --- Body domain (workouts, food, progress) ---

WorkoutEnvironment = Literal["home", "calisthenics", "gym"]
ExerciseMode = Literal["reps", "time"]
# Personalisation keys picked in the workout editor; the same lists live in
# the 0003 migration CHECKs and in the frontend appearance map.
WorkoutColor = Literal[
    "gold", "red", "orange", "yellow", "green",
    "teal", "blue", "violet", "rose", "slate",
]
WorkoutIcon = Literal[
    "dumbbell", "flame", "timer", "pulse", "footprints",
    "bike", "zap", "target", "mountain",
]


class ExerciseSearchItem(BaseModel):
    id: str
    name: str
    muscle: str
    muscles: list[str]
    equipment: str
    image_url: str | None


class ExerciseSearchResponse(BaseModel):
    items: list[ExerciseSearchItem]
    total: int
    muscles: list[str]


class PlannedExerciseInput(BaseModel):
    exercise_id: str = Field(min_length=1)
    mode: ExerciseMode
    sets: int | None = Field(default=None, ge=1, le=20)
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_sec: int | None = Field(default=None, ge=0, le=86400)
    weight_kg: float | None = Field(default=None, ge=0, le=500)


class PlannedExerciseOut(BaseModel):
    exercise_id: str
    name: str
    mode: str
    sets: int | None
    reps: int | None
    duration_sec: int | None
    weight_kg: float | None


class WorkoutTemplateInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    environment: WorkoutEnvironment
    color_key: WorkoutColor | None = None
    icon_key: WorkoutIcon | None = None
    is_timed: bool = False
    duration_sec: int | None = Field(default=None, ge=60, le=86400)
    exercises: list[PlannedExerciseInput] = Field(min_length=1, max_length=30)

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @model_validator(mode="after")
    def _timed_needs_duration(self):
        if self.is_timed and self.duration_sec is None:
            raise ValueError("A timed workout needs a duration")
        return self


class TemplateCreate(WorkoutTemplateInput):
    pass


class TemplateUpdate(WorkoutTemplateInput):
    pass


class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    environment: str
    color_key: WorkoutColor | None = None
    icon_key: WorkoutIcon | None = None
    is_timed: bool
    duration_sec: int | None
    exercises: list[PlannedExerciseOut]
    created_by: str
    created_at: datetime
    updated_at: datetime
    last_performed_on: date | None = None


class LogSetInput(BaseModel):
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_sec: int | None = Field(default=None, ge=0, le=86400)
    weight_kg: float | None = Field(default=None, ge=0, le=500)


class LogExerciseInput(BaseModel):
    exercise_id: str = Field(min_length=1)
    sets: list[LogSetInput] = Field(min_length=1, max_length=20)


class WorkoutLogInput(BaseModel):
    performed_on: date
    duration_sec: int | None = Field(default=None, ge=60, le=86400)
    notes: str | None = Field(default=None, max_length=2000)
    exercises: list[LogExerciseInput] = Field(min_length=1, max_length=30)


class LogCreate(WorkoutLogInput):
    pass


class LogUpdate(WorkoutLogInput):
    pass


class LogSetOut(BaseModel):
    reps: int | None
    duration_sec: int | None
    weight_kg: float | None


class LogExerciseOut(BaseModel):
    exercise_id: str
    name: str
    mode: str
    sets: list[LogSetOut]


class LogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    template_id: UUID | None
    workout_name: str
    environment: str
    color_key: WorkoutColor | None = None
    icon_key: WorkoutIcon | None = None
    is_timed: bool
    performed_on: date
    duration_sec: int | None
    exercises: list[LogExerciseOut]
    notes: str | None
    created_by: str
    created_at: datetime
    updated_at: datetime


class PaginatedWorkoutLogs(BaseModel):
    items: list[LogResponse]
    total: int


ProgressMetric = Literal["workouts", "minutes", "reps", "best_set"]


class ProgressPoint(BaseModel):
    week_start: date
    value: float | None


class ProgressComparison(BaseModel):
    current: float
    previous: float
    change_pct: float | None


class ProgressFocusOut(BaseModel):
    note: str
    agent: str


class ProgressResponse(BaseModel):
    metric: str
    unit: str
    points: list[ProgressPoint]
    comparison: ProgressComparison
    missing_duration: int = 0
    focus: ProgressFocusOut | None = None


class FoodEntryCreate(BaseModel):
    eaten_from: date
    eaten_to: date
    raw_text: str = Field(min_length=1, max_length=4000)

    @field_validator("raw_text", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @model_validator(mode="after")
    def _period(self):
        if self.eaten_to < self.eaten_from:
            raise ValueError("eaten_to must not be before eaten_from")
        if (self.eaten_to - self.eaten_from).days > 31:
            raise ValueError("A food entry covers at most 31 days")
        return self


class FoodEntryUpdate(BaseModel):
    eaten_from: date | None = None
    eaten_to: date | None = None
    raw_text: str | None = Field(default=None, min_length=1, max_length=4000)

    @field_validator("raw_text", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value


class FoodAnalysisEstimate(BaseModel):
    kcal_min: float = Field(ge=0)
    kcal_max: float = Field(ge=0)
    protein_g: float = Field(ge=0)
    carbs_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)

    @model_validator(mode="after")
    def _range(self):
        if self.kcal_min > self.kcal_max:
            raise ValueError("kcal_min must not exceed kcal_max")
        return self


class FoodAnalysisOut(BaseModel):
    summary: str = Field(min_length=1)
    estimate: FoodAnalysisEstimate
    observations: list[str]
    priority: int = Field(ge=1, le=3)


class FoodEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    eaten_from: date
    eaten_to: date
    raw_text: str
    analysis_status: str
    analysis: FoodAnalysisOut | None
    analysis_error: str | None
    neuro_comment: str | None
    analysis_started_at: datetime | None
    created_by: str
    created_at: datetime
    updated_at: datetime


class PaginatedFoodEntries(BaseModel):
    items: list[FoodEntryResponse]
    total: int


# --- Jobs, domain documents, proposals (agent automation) ---


class JobRunRequest(BaseModel):
    domain: str = Field(min_length=1, max_length=50)
    cadence: str = Field(min_length=1, max_length=30)
    as_of: date | None = None
    period_start: date | None = None
    period_end: date | None = None
    force: bool = False


class JobDefinitionOut(BaseModel):
    key: str
    domain: str
    cadence: str
    weekday: int | None
    description: str


class JobRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_key: str
    domain: str
    cadence: str
    period_start: date
    period_end: date
    trigger: str
    status: str
    agent_run_id: UUID | None
    output: dict
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DomainDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    domain: str
    title: str
    content_md: str
    version: int
    watermark_run_id: UUID | None
    watermark_at: datetime | None
    generated_by_agent_id: UUID | None
    created_at: datetime
    updated_at: datetime


class AgentProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    domain: str
    agent_id: UUID | None
    run_id: UUID | None
    report_id: UUID | None
    kind: str
    title: str
    rationale: str
    payload: dict
    base_template_id: UUID | None
    base_snapshot: dict | None
    status: str
    decided_at: datetime | None
    applied_resource_id: str | None
    presented_at: datetime | None
    user_seen_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AgentProposalDecision(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class AgentReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    domain: str
    agent_id: UUID | None
    agent_name: str | None = None
    run_id: UUID | None
    title: str
    summary: str
    priority: int
    payload: dict
    read_by_neuro_at: datetime | None
    user_seen_at: datetime | None = None
    created_at: datetime


class EventsSeenRequest(BaseModel):
    report_ids: list[UUID] = Field(default_factory=list)
    proposal_ids: list[UUID] = Field(default_factory=list)


# --- Finances ---

FinanceTxType = Literal["expense", "income", "atm_withdrawal"]


class FinanceCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    group: str = Field(min_length=1, max_length=30)
    merchant_keywords: list[str] = Field(default_factory=list)


class FinanceCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    group: str
    merchant_keywords: list
    is_system: bool
    created_at: datetime
    updated_at: datetime


class SubscriptionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    expected_amount_bam: float | None = Field(default=None, ge=0)
    billing_day: int | None = Field(default=None, ge=1, le=31)
    category_id: UUID | None = None
    merchant_keywords: list[str] = Field(default_factory=list)
    first_due_date: date | None = None


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    merchant_keywords: list
    expected_amount_bam: float | None
    billing_day: int | None
    category_id: UUID | None
    last_paid_at: datetime | None
    next_due_date: date | None
    missed_cycles: int = 0
    is_active: bool
    created_at: datetime
    updated_at: datetime


class MarkPaidRequest(BaseModel):
    amount_bam: float = Field(gt=0)
    occurred_at: datetime


class TransactionCreate(BaseModel):
    type: FinanceTxType
    amount_bam: float = Field(gt=0)
    merchant: str = Field(min_length=1, max_length=160)
    occurred_at: datetime
    category_id: UUID | None = None
    category_name: str | None = Field(default=None, max_length=64)
    category_group: str | None = Field(default=None, max_length=30)


class TransactionPatch(BaseModel):
    merchant: str | None = Field(default=None, min_length=1, max_length=160)
    amount_bam: float | None = Field(default=None, gt=0)
    type: FinanceTxType | None = None
    category_id: UUID | None = None
    occurred_at: datetime | None = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: str
    amount_bam: float
    original_amount: float | None
    original_currency: str
    fx_estimated: bool
    balance_after_bam: float | None
    merchant: str
    category_id: UUID | None
    category_name: str | None = None
    category_group: str | None = None
    subscription_id: UUID | None
    subscription_cycle_id: UUID | None
    source: str
    occurred_at: datetime
    created_at: datetime
    updated_at: datetime


class PaginatedTransactions(BaseModel):
    items: list[TransactionOut]
    total: int


class SmsWebhookRequest(BaseModel):
    sender: str = Field(min_length=1, max_length=100)
    raw_text: str = Field(min_length=1, max_length=5000)
    received_at: datetime | None = None
