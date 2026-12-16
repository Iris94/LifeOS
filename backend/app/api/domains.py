from fastapi import APIRouter

from app.core.domains import domain_options
from app.models.schemas import DomainResponse

router = APIRouter(tags=["domains"])


@router.get("/domains", response_model=list[DomainResponse])
async def list_domains() -> list[dict[str, str]]:
    return domain_options()
