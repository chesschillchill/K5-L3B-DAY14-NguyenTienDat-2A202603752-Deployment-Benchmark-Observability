"""
ADVANCED — Stateless Agent với Redis Session

Stateless = agent không giữ state trong memory.
Mọi state (session, conversation history) lưu trong Redis.

Tại sao stateless quan trọng khi scale?
  Instance 1: User A gửi request 1 → lưu session trong memory
  Instance 2: User A gửi request 2 → KHÔNG có session! Bug!

  ✅ Giải pháp: Lưu session trong Redis
  Bất kỳ instance nào cũng đọc được session của user.

Demo:
  docker compose up
  # Sau đó test multi-turn conversation
  python test_stateless.py
"""
import os
import time
import json
import logging
import uuid
from datetime import datetime, timezone
from contextlib import asynccontextmanager


from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from redis import Redis
from redis.exceptions import RedisError
import uvicorn
from utils.mock_llm import ask

redis_client = Redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    decode_responses=True,
    socket_connect_timeout=1,
    socket_timeout=1,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

START_TIME = time.time()
INSTANCE_ID = os.getenv("INSTANCE_ID", f"instance-{uuid.uuid4().hex[:6]}")


# ──────────────────────────────────────────────────────────
# Session Storage (Redis-backed, Stateless-compatible)
# ──────────────────────────────────────────────────────────

def load_session(session_id: str) -> dict:
    data = redis_client.get(f"session:{session_id}")
    return json.loads(data) if data else {}


def append_turn(session_id: str, question: str, answer: str) -> int:
    """Save one complete turn atomically, including concurrent updates."""
    key = f"session:{session_id}"
    timestamp = datetime.now(timezone.utc).isoformat()
    messages = [
        {"role": "user", "content": question, "timestamp": timestamp},
        {"role": "assistant", "content": answer, "timestamp": timestamp},
    ]

    def update_session(pipe):
        data = pipe.get(key)
        session = json.loads(data) if data else {}
        history = session.get("history", [])
        previous_turns = session.get("turn", sum(message["role"] == "user" for message in history))
        turn = previous_turns + 1
        session.update(history=(history + messages)[-20:], turn=turn)
        pipe.multi()
        pipe.setex(key, 3600, json.dumps(session))
        return turn

    return redis_client.transaction(update_session, key, value_from_callable=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting instance %s with Redis session storage", INSTANCE_ID)
    try:
        yield
    finally:
        redis_client.close()
        logger.info("Instance %s shutting down", INSTANCE_ID)


app = FastAPI(
    title="Stateless Agent",
    version="4.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ──────────────────────────────────────────────────────────
# Models
# ──────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question: str
    session_id: str | None = None  # None = tạo session mới


# ──────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────

@app.exception_handler(RedisError)
async def redis_unavailable(_: Request, __: RedisError):
    return JSONResponse(status_code=503, content={"detail": "Redis not available"})


@app.post("/chat")
def chat(body: ChatRequest):
    """Continue a session using history shared by every replica."""
    session_id = body.session_id or str(uuid.uuid4())
    redis_client.ping()
    answer = ask(body.question)
    turn = append_turn(session_id, body.question, answer)
    return {
        "session_id": session_id,
        "question": body.question,
        "answer": answer,
        "turn": turn,
        "served_by": INSTANCE_ID,
        "storage": "redis",
    }


@app.get("/chat/{session_id}/history")
def get_history(session_id: str):
    """Xem conversation history của một session."""
    session = load_session(session_id)
    if not session:
        raise HTTPException(404, f"Session {session_id} not found or expired")
    return {
        "session_id": session_id,
        "messages": session.get("history", []),
        "count": len(session.get("history", [])),
    }


@app.delete("/chat/{session_id}")
def delete_session(session_id: str):
    """Xóa session (user logout)."""
    redis_client.delete(f"session:{session_id}")
    return {"deleted": session_id}


# ──────────────────────────────────────────────────────────
# Health / Metrics
# ──────────────────────────────────────────────────────────

@app.get("/health")
def health():
    try:
        redis_ok = bool(redis_client.ping())
    except RedisError:
        redis_ok = False

    return {
        "status": "ok" if redis_ok else "degraded",
        "instance_id": INSTANCE_ID,
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "storage": "redis",
        "redis_connected": redis_ok,
    }


@app.get("/ready")
def ready():
    redis_client.ping()
    return {"ready": True, "instance": INSTANCE_ID}


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port, reload=True)
