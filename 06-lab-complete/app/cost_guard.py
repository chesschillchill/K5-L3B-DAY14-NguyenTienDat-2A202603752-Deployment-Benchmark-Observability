"""Reserve and reconcile LLM costs across workers with a shared Redis budget."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from .config import settings
from .redis_client import r

# Use integer nanodollars to avoid floating-point rounding near the limit.
NANODOLLARS_PER_USD = 1_000_000_000
INPUT_NANODOLLARS_PER_TOKEN = 150
OUTPUT_NANODOLLARS_PER_TOKEN = 600

reserve_cost = r.register_script("""
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
local budget = tonumber(ARGV[1])
local cost = tonumber(ARGV[2])
if used >= budget or used + cost > budget then
    return 0
end
redis.call('SET', KEYS[1], used + cost, 'EXAT', ARGV[3])
return 1
""")

reconcile_cost = r.register_script("""
if redis.call('EXISTS', KEYS[1]) == 1 then
    redis.call('INCRBY', KEYS[1], ARGV[1])
end
""")


@dataclass(frozen=True)
class Reservation:
    key: str
    amount: int


def token_cost(input_tokens: int, output_tokens: int) -> int:
    return input_tokens * INPUT_NANODOLLARS_PER_TOKEN + output_tokens * OUTPUT_NANODOLLARS_PER_TOKEN


def check_budget(input_tokens: int, max_output_tokens: int) -> Reservation:
    now = datetime.now(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if settings.daily_budget_usd is not None:
        budget = settings.daily_budget_usd
        period = f"day:{now:%Y-%m-%d}"
        expires = midnight + timedelta(days=1)
    else:
        budget = settings.monthly_budget_usd
        period = f"month:{now:%Y-%m}"
        expires = (midnight.replace(day=1) + timedelta(days=32)).replace(day=1)

    reservation = Reservation(f"agent:cost:{period}", token_cost(input_tokens, max_output_tokens))
    if not reserve_cost(
        keys=[reservation.key],
        args=[int(budget * NANODOLLARS_PER_USD), reservation.amount, int(expires.timestamp())],
    ):
        raise HTTPException(402, detail="LLM budget exceeded")
    return reservation


def record_cost(reservation: Reservation, input_tokens: int, output_tokens: int) -> None:
    difference = token_cost(input_tokens, output_tokens) - reservation.amount
    if difference:
        reconcile_cost(keys=[reservation.key], args=[difference])
