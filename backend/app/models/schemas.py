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
