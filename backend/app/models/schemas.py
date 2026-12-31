import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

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
    # Usage measured in our own database (last 30 days), attached by the
    # providers API; never a provider-reported quota.
    tokens_30d_in: int = 0
    tokens_30d_out: int = 0
    runs_30d: int = 0


class BalanceInfo(BaseModel):
    currency: str = ""
    total_balance: str = ""
    granted_balance: str = ""
    topped_up_balance: str = ""


class ProviderBalanceResponse(BaseModel):
    supported: bool
    balances: list[BalanceInfo] = Field(default_factory=list)
    error: str | None = None


class TestConnectionResponse(BaseModel):
    ok: bool
    provider_id: UUID
    model: str
    latency_ms: int | None = None
    error: str | None = None


# Assignable agent card colours (keys into the theme's --tag-* tokens;
# gold is deliberately absent — it belongs to Neuro).
# The identity palette (frontend palette.ts). Keys are stored, never renamed.
IdentityColor = Literal[
    "amber", "orange", "clay", "red", "wine", "rose", "violet", "cobalt",
    "blue", "petrol", "teal", "pine", "green", "olive", "yellow", "slate",
]
AgentColor = IdentityColor


class AgentCreate(BaseModel):
    # The slug is made by the server from the name; role is always "worker"
    # (an orchestrator cannot be created through the API).
    name: str = Field(min_length=1, max_length=200)
    domain: Domain
    instructions: str = Field(min_length=1, max_length=20000)
    provider_id: UUID | None = None
    model_override: str | None = Field(default=None, max_length=200)
    color_key: AgentColor | None = None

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
    color_key: AgentColor | None = None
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
    color_key: AgentColor | None
    allowed_tools: list[str]
    cron_schedule: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DomainResponse(BaseModel):
    key: str
    label: str


class ClarificationContext(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    title: str = Field(default="", max_length=300)
    context: dict = Field(default_factory=dict)
    # The agent that asked (the main chat addresses Neuro; Neuro delegates
    # the clarify_answer turn back to this agent).
    agent_slug: str = Field(default="", max_length=100)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    # Deprecated: chat context is topical (memory + domain documents),
    # not route-based. Accepted and ignored so older clients keep working.
    current_route: str = Field(default="", max_length=500)
    # Which agent the message goes to (Neuro by default). When proposal_id
    # is set, the message revises that pending proposal instead (the target
    # agent is the proposal's own agent).
    agent: str = Field(default="neuro", max_length=100)
    # Client-generated conversation (chat session) id; None keeps the
    # legacy single-thread behaviour for older clients.
    conversation_id: UUID | None = None
    proposal_id: UUID | None = None
    # Set when this turn answers a sub-agent's entry clarification; the
    # answer may become a durable rule in that agent's domain document.
    clarification: ClarificationContext | None = None
    # Voice mode: the reply will be spoken aloud (see api/voice.py), so
    # Neuro keeps it short and plain — capabilities are unchanged.
    voice: bool = False

    @field_validator("message", mode="before")
    @classmethod
    def _clean_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("agent", mode="before")
    @classmethod
    def _clean_agent(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower() or "neuro"
        return value


class VoiceSpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class VoiceTranscriptOut(BaseModel):
    # Empty when the recording holds no speech.
    text: str


class ClarificationOut(BaseModel):
    agent_slug: str
    question: str
    title: str


class ChatSegment(BaseModel):
    """One visible beat of a delegated answer (question/summary/answer).
    Presentation only — the dialogue itself is not stored."""

    agent: str
    kind: Literal["question", "summary", "answer"]
    text: str


class ChatResponse(BaseModel):
    reply: str
    agent: str
    segments: list[ChatSegment] = Field(default_factory=list)
    subagent_summary: str | None = None
    user_message_id: UUID | None = None
    assistant_message_id: UUID | None = None
    pending_action_id: UUID | None = None
    auto_action_id: UUID | None = None


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID | None = None
    agent_slug: str
    role: str
    text: str
    subagent_summary: str | None
    created_at: datetime


class ChatActionOut(BaseModel):
    """A delegated chat action awaiting (or having refused) the user's
    decision; rendered as a card in the chat thread."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID | None = None
    agent_slug: str
    domain: str | None = None
    kind: str
    title: str
    rationale: str = ""
    payload: dict
    status: str
    applied_resource_ids: list = []
    decided_at: datetime | None = None
    created_at: datetime


class ChatConversationOut(BaseModel):
    """One chat session in the history list: when it ran, how long, and
    a preview of its first user message."""

    id: UUID | None = None
    agent_slug: str
    started_at: datetime
    last_at: datetime
    message_count: int
    preview: str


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
    "clay", "wine", "cobalt", "petrol", "pine", "olive",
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
    # Optional micronutrients when inferable from the text; absent
    # (None) means "not estimated", never zero.
    fiber_g: float | None = Field(default=None, ge=0)
    sugar_g: float | None = Field(default=None, ge=0)
    sodium_mg: float | None = Field(default=None, ge=0)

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
    clarification: ClarificationOut | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedFoodEntries(BaseModel):
    items: list[FoodEntryResponse]
    total: int


# --- Car domain ---

_VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")


def _clean_optional_text(value: Any) -> Any:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


def _clean_vin(value: Any) -> Any:
    if isinstance(value, str):
        cleaned = value.strip().upper().replace(" ", "")
        if not cleaned:
            return None
        if not _VIN_RE.match(cleaned):
            raise ValueError("VIN must be 17 characters (letters and digits, no I/O/Q)")
        return cleaned
    return value


class VehicleCreate(BaseModel):
    make: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=100)
    year: int | None = Field(default=None, ge=1900, le=2100)
    body_type: str | None = Field(default=None, max_length=50)
    engine: str | None = Field(default=None, max_length=100)
    fuel_type: str | None = Field(default=None, max_length=50)
    transmission: str | None = Field(default=None, max_length=50)
    drivetrain: str | None = Field(default=None, max_length=50)
    vin: str | None = Field(default=None, max_length=17)
    plates: str | None = Field(default=None, max_length=20)
    purchase_date: date | None = None
    registration_expires: date | None = None
    initial_mileage_km: int | None = Field(default=None, ge=0)
    next_service_km: int | None = Field(default=None, ge=0)

    @field_validator("make", "model", mode="before")
    @classmethod
    def _clean_required(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator(
        "body_type", "engine", "fuel_type", "transmission", "drivetrain", "plates",
        mode="before",
    )
    @classmethod
    def _clean_optional(cls, value: Any) -> Any:
        return _clean_optional_text(value)

    @field_validator("vin", mode="before")
    @classmethod
    def _clean_vin_value(cls, value: Any) -> Any:
        return _clean_vin(value)


class VehicleUpdate(BaseModel):
    make: str | None = Field(default=None, min_length=1, max_length=100)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    year: int | None = Field(default=None, ge=1900, le=2100)
    body_type: str | None = Field(default=None, max_length=50)
    engine: str | None = Field(default=None, max_length=100)
    fuel_type: str | None = Field(default=None, max_length=50)
    transmission: str | None = Field(default=None, max_length=50)
    drivetrain: str | None = Field(default=None, max_length=50)
    vin: str | None = Field(default=None, max_length=17)
    plates: str | None = Field(default=None, max_length=20)
    purchase_date: date | None = None
    registration_expires: date | None = None
    initial_mileage_km: int | None = Field(default=None, ge=0)
    next_service_km: int | None = Field(default=None, ge=0)

    @field_validator("make", "model", mode="before")
    @classmethod
    def _clean_required(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator(
        "body_type", "engine", "fuel_type", "transmission", "drivetrain", "plates",
        mode="before",
    )
    @classmethod
    def _clean_optional(cls, value: Any) -> Any:
        return _clean_optional_text(value)

    @field_validator("vin", mode="before")
    @classmethod
    def _clean_vin_value(cls, value: Any) -> Any:
        return _clean_vin(value)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    make: str
    model: str
    year: int | None
    body_type: str | None
    engine: str | None
    fuel_type: str | None
    transmission: str | None
    drivetrain: str | None
    vin: str | None
    plates: str | None
    purchase_date: date | None
    registration_expires: date | None
    initial_mileage_km: int | None
    next_service_km: int | None = None
    created_at: datetime
    updated_at: datetime


class CarEntryCreate(BaseModel):
    kind: Literal["mileage", "note", "service"]
    mileage_km: int | None = Field(default=None, ge=0)
    text: str = Field(default="", max_length=2000)
    occurred_on: date

    @model_validator(mode="after")
    def _kind_rules(self) -> "CarEntryCreate":
        if self.kind == "mileage" and self.mileage_km is None:
            raise ValueError("mileage entry needs mileage_km")
        if self.kind == "note":
            if self.mileage_km is not None:
                raise ValueError("note entry cannot carry mileage_km")
            if not self.text.strip():
                raise ValueError("note entry needs text")
        if self.kind == "service" and not self.text.strip():
            raise ValueError("service entry needs text (what was done)")
        return self


class PaginatedCarEntries(BaseModel):
    items: list["CarEntryOut"]
    total: int


class MileagePointOut(BaseModel):
    date: str
    km: int


class MileagePointsOut(BaseModel):
    points: list[MileagePointOut] = Field(default_factory=list)
    current_km: int | None = None
    last_big_service_km: int | None = None


class CarEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    vehicle_id: UUID
    kind: str
    mileage_km: int | None
    text: str
    occurred_on: date
    clarification: ClarificationOut | None = None
    created_at: datetime
    updated_at: datetime


class CarLocationPingRequest(BaseModel):
    """One GPS sample from the phone (MacroDroid) during a possible trip."""

    vehicle_id: UUID | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    # MacroDroid's "Last known location" magic text is one "lat,lon"
    # string; accepted as an alternative to separate lat/lon fields.
    location: str | None = Field(default=None, max_length=100)
    accuracy_m: float | None = Field(default=None, ge=0, le=10000)
    speed_mps: float | None = Field(default=None, ge=0, le=200)
    # Optional: MacroDroid sends no formatted timestamp reliably across
    # versions; server receipt time is close enough for trip maths.
    recorded_at: datetime | None = None
    activity: str = Field(default="", max_length=40)

    @model_validator(mode="after")
    def _coords(self) -> "CarLocationPingRequest":
        if self.lat is None or self.lon is None:
            raw = (self.location or "").strip()
            parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
            if len(parts) != 2:
                raise ValueError("lat/lon or location 'lat,lon' is required")
            try:
                lat, lon = float(parts[0]), float(parts[1])
            except ValueError as exc:
                raise ValueError("location must be 'lat,lon' numbers") from exc
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("location coordinates out of range")
            self.lat, self.lon = lat, lon
        return self


class VinDecodeOut(BaseModel):
    vin: str
    make: str | None = None
    model: str | None = None
    year: int | None = None
    body_type: str | None = None
    engine: str | None = None
    fuel_type: str | None = None
    transmission: str | None = None
    drivetrain: str | None = None


# --- Goals domain ---

GoalStatus = Literal["active", "extended", "completed", "failed"]
GoalDomain = Literal["body", "goals", "finances", "car", "schedule", "projects"]


class GoalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(default="", max_length=4000)
    domain: GoalDomain | None = None
    extra_domains: list[GoalDomain] = Field(default_factory=list)
    target_date: date | None = None
    target_amount_bam: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("text", mode="before")
    @classmethod
    def _clean_goal_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    text: str | None = Field(default=None, max_length=4000)
    domain: GoalDomain | None = None
    extra_domains: list[GoalDomain] | None = None
    target_date: date | None = None
    target_amount_bam: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("text", mode="before")
    @classmethod
    def _clean_goal_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class GoalStatusUpdate(BaseModel):
    status: GoalStatus
    target_date: date | None = None


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    text: str
    domain: str | None
    extra_domains: list[str] = Field(default_factory=list)
    target_date: date | None
    target_amount_bam: Decimal | None
    monthly_saving_bam: Decimal | None
    # Planned savings rows for this goal in the current month (computed
    # in the API layer; 0 when the finance daily job has not run yet).
    saved_this_month_bam: Decimal = Decimal("0")
    finance_note: str
    status: str
    clarification: ClarificationOut | None = None
    created_at: datetime
    updated_at: datetime


# --- Schedule domain ---

ScheduleEventKind = Literal["event", "birthday", "deadline", "appointment", "reminder"]
ScheduleDomain = Literal["body", "goals", "finances", "car", "schedule", "projects"]


class ScheduleEventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    event_date: date
    kind: ScheduleEventKind = "event"
    yearly: bool = False
    remind_before_days: int = Field(default=7, ge=0, le=365)
    notes: str = Field(default="", max_length=2000)
    domain: ScheduleDomain | None = None
    extra_domains: list[ScheduleDomain] = Field(default_factory=list)
    amount_bam: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_sched_title(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _clean_sched_notes(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class ScheduleEventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    event_date: date | None = None
    kind: ScheduleEventKind | None = None
    yearly: bool | None = None
    remind_before_days: int | None = Field(default=None, ge=0, le=365)
    notes: str | None = Field(default=None, max_length=2000)
    domain: ScheduleDomain | None = None
    extra_domains: list[ScheduleDomain] | None = None
    amount_bam: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_sched_title(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _clean_sched_notes(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class ScheduleEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    event_date: date
    kind: str
    yearly: bool
    remind_before_days: int
    notes: str
    domain: str | None
    extra_domains: list[str] = Field(default_factory=list)
    amount_bam: Decimal | None
    clarification: ClarificationOut | None = None
    created_at: datetime
    updated_at: datetime


class ScheduleNoteCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    on_date: date | None = None

    @field_validator("text", mode="before")
    @classmethod
    def _clean_note_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value


class ScheduleNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    text: str
    on_date: date | None
    done: bool
    created_at: datetime
    updated_at: datetime


class ScheduleActionInput(BaseModel):
    action: Literal[
        "create_event", "update_event", "delete_event",
        "create_note", "complete_note", "delete_note",
    ]
    event: ScheduleEventCreate | None = None
    note: ScheduleNoteCreate | None = None
    event_id: UUID | None = None
    note_id: UUID | None = None


class ScheduleExtractOut(BaseModel):
    reply: str = Field(min_length=1)
    actions: list[ScheduleActionInput] = Field(default_factory=list, max_length=10)
    # True when the actions are inferred from a mere mention, not an
    # explicit command: Python may hold financial/destructive ones for
    # the user's confirmation (low-risk factual ones apply with undo).
    requires_confirmation: bool = False


class CarActionInput(BaseModel):
    action: Literal[
        "update_vehicle",
        "create_mileage_entry",
        "create_vehicle",
        "create_entry",
        "delete_entry",
        "delete_vehicle",
    ]
    vehicle_id: UUID | None = None
    entry_id: UUID | None = None
    kind: Literal["mileage", "note", "service"] | None = None
    vehicle: VehicleCreate | None = None
    # VehicleUpdate-shaped fields for update_vehicle (only what the user stated).
    # The car_extract contract advertises these as `object | null`, and
    # models emit explicit nulls for unused action keys — a bare dict
    # here failed the whole turn to a summary fallback.
    fields: dict | None = None
    mileage_km: int | None = Field(default=None, ge=0)
    occurred_on: date | None = None
    text: str | None = Field(default=None, max_length=2000)


class CarExtractOut(BaseModel):
    reply: str = Field(min_length=1)
    actions: list[CarActionInput] = Field(default_factory=list, max_length=10)
    requires_confirmation: bool = False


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


class CouncilMessageOut(BaseModel):
    round: int
    kind: str
    agent_slug: str
    agent_name: str
    domain: str | None = None
    text: str
    text_bs: str | None = None


class CouncilOut(BaseModel):
    id: UUID
    title: str
    summary: str
    title_bs: str = ""
    summary_bs: str = ""
    created_at: datetime
    viewed_at: datetime | None = None
    messages: list[CouncilMessageOut] = Field(default_factory=list)

    @classmethod
    def from_row(cls, row) -> "CouncilOut":
        return cls(
            id=row.id,
            title=row.title,
            summary=row.summary,
            title_bs=getattr(row, "title_bs", "") or "",
            summary_bs=getattr(row, "summary_bs", "") or "",
            created_at=row.created_at,
            viewed_at=row.viewed_at,
            messages=list(row.transcript or []),
        )


class AgentProposalDecision(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)
    # What a finance question asks for (services/finances/questions.py).
    answer: dict | None = None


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


# --- Projects domain ---

ProjectStatus = Literal["idea", "shaping", "active", "paused", "done"]
RepoName = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
]


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)
    status: ProjectStatus = "idea"
    # Without one the server picks the colour the fewest projects wear.
    color_key: IdentityColor | None = None
    target_date: date | None = None
    budget_bam: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    goal_id: UUID | None = None
    extra_domains: list[ScheduleDomain] = Field(default_factory=list)
    repo_full_name: RepoName | None = None
    repo_branch: str | None = Field(default=None, min_length=1, max_length=200)
    nightly_enabled: bool = False

    @field_validator("title", mode="before")
    @classmethod
    def _clean_project_title(cls, value: Any) -> Any:
        return _non_empty(value) if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def _clean_project_description(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ProjectUpdate(BaseModel):
    """Only the fields that are sent change."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    progress_md: str | None = Field(default=None, max_length=20000)
    status: ProjectStatus | None = None
    color_key: IdentityColor | None = None
    target_date: date | None = None
    budget_bam: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    goal_id: UUID | None = None
    extra_domains: list[ScheduleDomain] | None = None
    repo_full_name: RepoName | None = None
    repo_branch: str | None = Field(default=None, min_length=1, max_length=200)
    nightly_enabled: bool | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _clean_project_title(cls, value: Any) -> Any:
        return _non_empty(value) if isinstance(value, str) else value


class ProjectWorkRequest(BaseModel):
    """An order for the agent: work on it now (quick). Deep night work is
    the every-night tick, never a one-time order."""

    request: str = Field(default="", max_length=4000)
    when: Literal["now"] = "now"


class ProjectItemOut(BaseModel):
    id: str
    text: str
    done_when: str = ""
    status: str = "open"
    note: str = ""


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str
    progress_md: str
    progress_previous_md: str
    progress_updated_at: datetime | None
    status: ProjectStatus
    color_key: IdentityColor | None
    target_date: date | None
    budget_bam: Decimal | None
    goal_id: UUID | None
    extra_domains: list[str] = Field(default_factory=list)
    repo_full_name: str | None
    repo_branch: str
    nightly_enabled: bool
    last_checked_at: datetime | None
    work_note: str
    work_failed: bool
    # Computed for the page.
    working: bool = False
    spent_bam: Decimal = Decimal("0")
    latest_version: int | None = None
    waiting_document_id: UUID | None = None
    items: list[ProjectItemOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ProjectResponseIn(BaseModel):
    """The response to a version of a project without a repository."""

    response_md: str = Field(max_length=60_000)


class ProjectDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    version: int | None
    title: str
    mode: str
    status: str
    content_md: str
    response_md: str = ""
    path: str | None
    commit_sha: str | None
    created_at: datetime
    updated_at: datetime


# --- Hunt ---

HuntKind = Literal["job", "freelance", "offer", "deal", "provider", "client", "custom"]
HuntStatus = Literal["active", "paused", "done"]
HuntScheduleKind = Literal["once", "daily", "interval", "weekly", "monthly_day"]
HuntEntryStatus = Literal["new", "seen", "starred", "dismissed", "archived"]


def _clean_hunt_title(value: Any) -> Any:
    return _non_empty(value) if isinstance(value, str) else value


class HuntCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)
    kind: HuntKind = "custom"
    keywords: list[str] = Field(default_factory=list, max_length=20)
    include_domains: list[str] = Field(default_factory=list, max_length=10)
    exclude_terms: list[str] = Field(default_factory=list, max_length=20)
    geography: str = Field(default="", max_length=200)
    price_min: Decimal | None = Field(default=None, ge=0)
    price_max: Decimal | None = Field(default=None, ge=0)
    price_currency: str = Field(default="", max_length=10)
    max_age_days: int = Field(default=30, ge=1, le=365)
    want_contacts: bool = True
    schedule_kind: HuntScheduleKind = "weekly"
    interval_days: int = Field(default=7, ge=1, le=30)
    weekday: int | None = Field(default=None, ge=0, le=6)
    month_day: int = Field(default=15, ge=1, le=28)
    goal_id: UUID | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: Any) -> Any:
        return _clean_hunt_title(value)


class HuntUpdate(BaseModel):
    """Only the fields that are sent change."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    kind: HuntKind | None = None
    status: HuntStatus | None = None
    keywords: list[str] | None = Field(default=None, max_length=20)
    include_domains: list[str] | None = Field(default=None, max_length=10)
    exclude_terms: list[str] | None = Field(default=None, max_length=20)
    geography: str | None = Field(default=None, max_length=200)
    price_min: Decimal | None = Field(default=None, ge=0)
    price_max: Decimal | None = Field(default=None, ge=0)
    price_currency: str | None = Field(default=None, max_length=10)
    max_age_days: int | None = Field(default=None, ge=1, le=365)
    want_contacts: bool | None = None
    schedule_kind: HuntScheduleKind | None = None
    interval_days: int | None = Field(default=None, ge=1, le=30)
    weekday: int | None = Field(default=None, ge=0, le=6)
    month_day: int | None = Field(default=None, ge=1, le=28)
    goal_id: UUID | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: Any) -> Any:
        return _clean_hunt_title(value)


class HuntOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str
    kind: str
    status: str
    keywords: list
    include_domains: list
    exclude_terms: list
    geography: str
    price_min: Decimal | None
    price_max: Decimal | None
    price_currency: str
    max_age_days: int
    want_contacts: bool
    schedule_kind: str
    interval_days: int
    weekday: int | None
    month_day: int
    next_due_at: datetime | None
    last_run_at: datetime | None
    last_run_note: str
    last_run_failed: bool
    progress_md: str
    goal_id: UUID | None
    created_at: datetime
    updated_at: datetime
    # Computed for the page.
    new_count: int = 0
    waiting_question_id: UUID | None = None


class HuntEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hunt_id: UUID
    kind: str
    title: str
    org: str
    url: str
    source_domain: str
    provider: str
    published_at: datetime | None
    snippet: str
    price_amount: Decimal | None
    price_currency: str
    contact_name: str
    contact_title: str
    contact_email: str
    contact_phone: str
    contact_url: str
    first_seen_at: datetime
    last_seen_at: datetime
    seen_count: int
    status: str
    created_at: datetime
    updated_at: datetime


class HuntEntryUpdate(BaseModel):
    status: HuntEntryStatus


# --- Integrations ---


class IntegrationOut(BaseModel):
    kind: str
    label: str
    secret_label: str
    help: str
    connected: bool
    status: str
    last_error: str
    last_tested_at: datetime | None
    # Daily budget (services with a free plan only), counted by us.
    used_today: int | None = None
    daily_limit: int | None = None
    limit_unit: str = ""


class IntegrationSecret(BaseModel):
    secret: str = Field(min_length=8, max_length=1000)

    @field_validator("secret", mode="before")
    @classmethod
    def _strip_secret(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class IntegrationTestOut(BaseModel):
    ok: bool
    detail: str = ""


class RepositoryOut(BaseModel):
    full_name: str
    default_branch: str
    private: bool
    description: str = ""
    language: str | None = None
    pushed_at: datetime | None = None


# --- Finances ---

FinanceEntryType = Literal["income", "expense"]
FinanceMonthlyKind = Literal["subscription", "recurring"]
FinanceTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
FinanceNotes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
FinanceAmount = Annotated[Decimal, Field(max_digits=10, decimal_places=2)]


class FinanceCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: FinanceEntryType
    name: str


class TransactionCreate(BaseModel):
    type: FinanceEntryType
    title: FinanceTitle
    amount: FinanceAmount = Field(gt=0)
    at: datetime  # without an offset: local time
    notes: FinanceNotes = ""
    # Optional origin-domain tag: the row then also shows in that
    # domain's Connected services section and job facts.
    domain: Literal["body", "goals", "car", "schedule", "projects"] | None = None
    # Additional visibility domains (multi-pick); primary domain above
    # still owns counting/grouping so the row is counted once.
    extra_domains: list[Literal["body", "goals", "car", "schedule", "projects"]] = Field(default_factory=list)
    project_id: UUID | None = None


class TransactionPatch(BaseModel):
    """Only the fields that are sent change; a null category means Other,
    a null domain clears the tag."""

    type: FinanceEntryType | None = None
    title: FinanceTitle | None = None
    amount: FinanceAmount | None = None
    at: datetime | None = None
    notes: FinanceNotes | None = None
    category_id: UUID | None = None
    domain: Literal["body", "goals", "car", "schedule", "projects"] | None = None
    extra_domains: list[Literal["body", "goals", "car", "schedule", "projects"]] | None = None
    project_id: UUID | None = None


class TransactionStatusRequest(BaseModel):
    status: Literal["completed", "skipped", "expected"]
    at: datetime | None = None


class MonthlyKindRequest(BaseModel):
    kind: FinanceMonthlyKind


FinanceCadence = Literal["monthly", "yearly"]


class RepeatRequest(MonthlyKindRequest):
    cadence: FinanceCadence = "monthly"


LinkableDomain = Literal["body", "goals", "car", "schedule", "projects"]


class DomainEntryCreate(BaseModel):
    """A tagged money input created for a domain (system/agent paths)."""

    domain: LinkableDomain
    type: Literal["income", "expense", "savings"]
    title: FinanceTitle
    amount: FinanceAmount = Field(gt=0)
    kind: Literal["subscription", "recurring", "planned"] = "planned"
    on_date: date | None = None
    notes: FinanceNotes = ""


class TransactionOut(BaseModel):
    id: UUID
    type: Literal["income", "expense", "savings"]
    kind: Literal["subscription", "recurring", "planned"] | None
    status: Literal["expected", "completed", "skipped"]
    title: str
    notes: str
    amount: float
    at: str  # local time, YYYY-MM-DDTHH:mm
    category_id: UUID | None
    category: str
    monthly_id: UUID | None
    period_month: str | None
    domain: str | None = None
    extra_domains: list[str] = Field(default_factory=list)
    project_id: UUID | None = None
    closes_month: str | None
    repeats: bool  # the item behind it is still active
    cadence: FinanceCadence | None = None
    source: Literal["manual", "sms", "system"]
    clarification: ClarificationOut | None = None


class PaginatedTransactions(BaseModel):
    items: list[TransactionOut]
    total: int


class FinanceMonthFacts(BaseModel):
    received: float
    expected_income: float
    spent: float
    reserved: float
    set_aside: float
    available: float
    in_hand: float


class FinanceCategoryTotal(BaseModel):
    category: str
    amount: float


class FinanceYearlyItem(BaseModel):
    id: UUID
    type: Literal["income", "expense"]
    kind: FinanceMonthlyKind
    title: str
    amount: float
    next_due: date


class FinanceOverviewOut(BaseModel):
    month: str
    facts: FinanceMonthFacts
    # One-off transactions only; the monthly ones are in ``monthly``.
    income: list[FinanceCategoryTotal]
    expenses: list[FinanceCategoryTotal]
    savings_total: float
    savings_planned: list[TransactionOut]
    # Rows of repeating items, monthly and yearly (see ``cadence``).
    monthly: list[TransactionOut]
    yearly: list[FinanceYearlyItem] = Field(default_factory=list)
    # Rows tagged with an origin domain (this month, plus overdue expected);
    # the charts group these separately so nothing is counted twice.
    domain_rows: list[TransactionOut] = Field(default_factory=list)


class CashFlowPoint(BaseModel):
    date: date
    income: float
    expense: float


class SmsWebhookRequest(BaseModel):
    sender: str = Field(min_length=1, max_length=100)
    raw_text: str = Field(min_length=1, max_length=5000)
    received_at: datetime | None = None
