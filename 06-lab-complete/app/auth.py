"""Authenticate agent requests with the configured API key."""

from secrets import compare_digest

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from .config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(api_key: str | None = Security(api_key_header)) -> str:
    expected = settings.agent_api_key
    if not api_key or not expected or not compare_digest(api_key.encode(), expected.encode()):
        raise HTTPException(401, detail="Invalid or missing API key")
    return api_key
