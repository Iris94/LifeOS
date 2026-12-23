from enum import StrEnum


class Domain(StrEnum):
    BODY = "body"
    GOALS = "goals"
    FINANCES = "finances"
    CAR = "car"
    SCHEDULE = "schedule"
    PROJECTS = "projects"
    HUNT = "hunt"


LABELS: dict[Domain, str] = {
    Domain.BODY: "Body",
    Domain.GOALS: "Goals",
    Domain.FINANCES: "Finances",
    Domain.CAR: "Car",
    Domain.SCHEDULE: "Schedule",
    Domain.PROJECTS: "Projects",
    Domain.HUNT: "Hunt",
}


def domain_options() -> list[dict[str, str]]:
    """The public domain list (GET /api/domains), in definition order."""
    return [{"key": domain.value, "label": LABELS[domain]} for domain in Domain]
