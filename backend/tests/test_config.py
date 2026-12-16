from app.core.config import Settings


def test_plain_postgres_url_is_normalised_to_asyncpg():
    settings = Settings(database_url="postgresql://user:pass@host:5432/db")

    assert settings.database_url.startswith("postgresql+asyncpg://")


def test_asyncpg_url_is_kept_as_is():
    settings = Settings(database_url="postgresql+asyncpg://user:pass@host:5432/db")

    assert settings.database_url.startswith("postgresql+asyncpg://")
