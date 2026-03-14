from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, field_validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import pika
import json
import logging
import re
import os
import threading
from typing import Optional
from datetime import datetime
import redis

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
RESULT_TTL_SECONDS = int(os.getenv("RESULT_TTL_SECONDS", "1800"))
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "coderunner")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "")
ALLOWED_LANGUAGES = {"python", "java", "cpp"}
MAX_CODE_LENGTH = 50_000
MAX_INPUT_LENGTH = 10_000
EXCHANGE_NAME = "code-execution"

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Code Execution API", version="3.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

redis_client = redis.Redis(
    host="redis",
    port=6379,
    db=0,
    password=REDIS_PASSWORD,
    decode_responses=True,
)

_rmq_connection = None
_rmq_channel = None
_rmq_lock = threading.Lock()


def _get_rmq_channel():
    """Return a RabbitMQ channel, reconnecting if needed. NOT thread-safe on its own."""
    global _rmq_connection, _rmq_channel

    if _rmq_connection and _rmq_connection.is_open and _rmq_channel and _rmq_channel.is_open:
        return _rmq_channel

    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    _rmq_connection = pika.BlockingConnection(
        pika.ConnectionParameters(
            host=RABBITMQ_HOST,
            port=5672,
            credentials=credentials,
            heartbeat=600,
            blocked_connection_timeout=300,
        )
    )
    _rmq_channel = _rmq_connection.channel()

    _rmq_channel.exchange_declare(
        exchange=EXCHANGE_NAME, exchange_type="direct", durable=True
    )
    for lang in ALLOWED_LANGUAGES:
        queue = f"{lang}-queue"
        _rmq_channel.queue_declare(queue=queue, durable=True)
        _rmq_channel.queue_bind(exchange=EXCHANGE_NAME, queue=queue, routing_key=lang)

    logger.info("RabbitMQ connection established, exchange and queues declared")
    return _rmq_channel


def publish_message(routing_key: str, message: dict):
    with _rmq_lock:
        channel = _get_rmq_channel()
        channel.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key=routing_key,
            body=json.dumps(message),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
            ),
        )


class CodeRequest(BaseModel):
    code: str
    language: str
    input_data: str = ""
    user_id: Optional[str] = None

    @field_validator("language")
    @classmethod
    def validate_language(cls, v):
        v = v.lower().strip()
        if v not in ALLOWED_LANGUAGES:
            raise ValueError(f"Unsupported language: {v}. Allowed: {ALLOWED_LANGUAGES}")
        return v

    @field_validator("code")
    @classmethod
    def validate_code(cls, v):
        if not v or not v.strip():
            raise ValueError("Code cannot be empty")
        if len(v) > MAX_CODE_LENGTH:
            raise ValueError(f"Code exceeds max length of {MAX_CODE_LENGTH} characters")
        return v

    @field_validator("input_data")
    @classmethod
    def validate_input_data(cls, v):
        if len(v) > MAX_INPUT_LENGTH:
            raise ValueError(f"Input exceeds max length of {MAX_INPUT_LENGTH} characters")
        return v

    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, v):
        if v is not None and not re.match(r"^[a-zA-Z0-9_-]{1,64}$", v):
            raise ValueError("Invalid user_id format")
        return v


class CodeResponse(BaseModel):
    message: str
    request_id: str
    status: str
    timestamp: str


class CodeResult(BaseModel):
    request_id: str
    language: str
    output: dict
    status: str


@app.on_event("startup")
async def startup_event():
    with _rmq_lock:
        _get_rmq_channel()
    logger.info("FastAPI app started")


@app.on_event("shutdown")
async def shutdown_event():
    global _rmq_connection
    if _rmq_connection and _rmq_connection.is_open:
        _rmq_connection.close()
        logger.info("RabbitMQ connection closed")


@app.post("/submit-code", response_model=CodeResponse)
@limiter.limit("10/minute")
def submit_code(request: CodeRequest, req: Request):
    try:
        request_id = f"req_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
        timestamp = datetime.now().isoformat()

        message = {
            "request_id": request_id,
            "code": request.code,
            "language": request.language,
            "input_data": request.input_data,
            "user_id": request.user_id,
            "timestamp": timestamp,
            "status": "submitted",
        }

        publish_message(routing_key=request.language, message=message)

        redis_client.setex(
            request_id,
            RESULT_TTL_SECONDS,
            json.dumps({"status": "queued", "timestamp": timestamp}),
        )

        return CodeResponse(
            message="Code submitted successfully to processing queue",
            request_id=request_id,
            status="queued",
            timestamp=timestamp,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Submit failed: {e}")
        raise HTTPException(status_code=500, detail="Failed to submit code")


@app.post("/submit-result")
def submit_result(result: CodeResult):
    result_data = result.dict()
    result_data["timestamp"] = datetime.now().isoformat()
    redis_client.setex(
        result.request_id,
        RESULT_TTL_SECONDS,
        json.dumps(result_data),
    )
    return {"message": "Result stored in Redis"}


@app.get("/get-result/{request_id}")
def get_result(request_id: str):
    if not re.match(r"^req_\d{8}_\d{6}_\d+$", request_id):
        raise HTTPException(status_code=400, detail="Invalid request ID format")
    result = redis_client.get(request_id)
    if not result:
        return {"status": "pending", "output": None}
    return json.loads(result)


@app.get("/health")
def health_check():
    try:
        redis_client.ping()
        redis_status = "ok"
    except Exception:
        redis_status = "error"

    rmq_status = "ok" if (_rmq_connection and _rmq_connection.is_open) else "error"

    return {"status": "ok", "redis": redis_status, "rabbitmq": rmq_status}
