"""Enforce a sliding window across all agent instances."""

from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException

from .config import settings
from .redis_client import r

# Use Redis time and modify the window atomically across concurrent workers.
admit_request = r.register_script("""
local now = redis.call('TIME')
local now_ms = now[1] * 1000 + math.floor(now[2] / 1000)
local cutoff = now_ms - 60000
local limit = tonumber(ARGV[1])
if limit <= 0 then
    return 60
end
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', cutoff)
if redis.call('ZCARD', KEYS[1]) >= limit then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return math.ceil((tonumber(oldest[2]) - cutoff) / 1000)
end
redis.call('ZADD', KEYS[1], now_ms, ARGV[2])
redis.call('PEXPIRE', KEYS[1], 60000)
return 0
""")


def check_rate_limit(key: str) -> None:
    fingerprint = sha256(key.encode()).hexdigest()
    retry_after = admit_request(
        keys=[f"agent:rate:{fingerprint}"],
        args=[settings.rate_limit_per_minute, uuid4().hex],
    )
    if retry_after:
        raise HTTPException(
            429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )
