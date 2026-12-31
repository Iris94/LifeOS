import json
import re
from functools import lru_cache
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "exercises.json"
IMAGE_BASE_URL = (
    "https://cdn.jsdelivr.net/gh/yuhonas/free-exercise-db"
    "@1970b4a8326c2e2f65d289aca7f9b7420fddf48e/exercises"
)

# Environment -> equipment values as they appear in exercises.json.
ENVIRONMENT_EQUIPMENT: dict[str, set[str]] = {
    "calisthenics": {"body only"},
    "home": {"body only", "dumbbell"},
}
# Rope jumping has equipment "other", so it joins home/calisthenics by id,
# not by equipment.
ALWAYS_INCLUDED_IDS = {"Rope_Jumping"}


@lru_cache(maxsize=1)
def _load_exercises() -> tuple[dict, ...]:
    with DATA_PATH.open(encoding="utf-8") as handle:
        return tuple(json.load(handle))


@lru_cache(maxsize=1)
def _by_id() -> dict[str, dict]:
    return {exercise["id"]: exercise for exercise in _load_exercises()}


def get_exercise(exercise_id: str) -> dict | None:
    return _by_id().get(exercise_id)


def catalogue_ids() -> set[str]:
    return set(_by_id())


def catalogue_for_agent() -> list[str]:
    """Compact one-line-per-exercise catalogue for agent prompts:
    ``id|name|primary muscle|equipment`` for every catalogue entry,
    sorted by name (the frontend picker order). Sent only on turns
    that may design a workout, never persisted in run inputs."""
    return [
        f"{exercise['id']}|{exercise['name']}|{(exercise.get('primaryMuscles') or [''])[0]}|{exercise.get('equipment') or ''}"
        for exercise in sorted(_load_exercises(), key=lambda e: e["name"].lower())
    ]


def image_url(exercise: dict) -> str | None:
    images = exercise.get("images") or []
    if not images:
        return None
    return f"{IMAGE_BASE_URL}/{images[0]}"


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("-", " ").replace("_", " ")).strip()


def _in_environment(exercise: dict, environment: str | None) -> bool:
    if environment is None or environment == "gym":
        return True
    allowed = ENVIRONMENT_EQUIPMENT.get(environment, set())
    return exercise.get("equipment") in allowed or exercise["id"] in ALWAYS_INCLUDED_IDS


def search_exercises(
    environment: str | None = None,
    query: str | None = None,
    muscle: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    """Searches the catalogue. Returns one page plus the total count and the
    muscle list of the environment (for the picker's filter select)."""
    pool = [
        exercise
        for exercise in _load_exercises()
        if _in_environment(exercise, environment)
    ]
    muscles = sorted(
        {name for exercise in pool for name in exercise.get("primaryMuscles", [])}
    )

    if muscle:
        wanted = muscle.lower()
        pool = [
            exercise
            for exercise in pool
            if wanted in {name.lower() for name in exercise.get("primaryMuscles", [])}
        ]
    if query and query.strip():
        needle = _normalize(query)
        pool = [
            exercise
            for exercise in pool
            if needle in _normalize(exercise["name"])
            or needle in _normalize(exercise["id"])
        ]

    pool.sort(key=lambda exercise: exercise["name"].lower())
    total = len(pool)
    items = [
        {
            "id": exercise["id"],
            "name": exercise["name"],
            "muscle": (exercise.get("primaryMuscles") or [""])[0],
            "muscles": list(exercise.get("primaryMuscles") or []),
            "equipment": exercise.get("equipment") or "",
            "image_url": image_url(exercise),
        }
        for exercise in pool[offset : offset + limit]
    ]
    return {"items": items, "total": total, "muscles": muscles}
