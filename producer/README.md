# Producer — FastAPI Code Execution API

FastAPI service that receives code submissions, publishes them to RabbitMQ, and stores results in Redis.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/submit-code` | Submit code (rate limited: 10 req/min) |
| GET | `/get-result/{request_id}` | Fetch execution result |
| POST | `/submit-result` | Internal: consumers post results here |
| GET | `/health` | Health check |

## Message Flow

1. Client POSTs `{code, language, input_data}` to `/submit-code`.
2. Producer validates input (length, language, format) and publishes to the RabbitMQ `code-execution` direct exchange with routing key = language.
3. Redis stores `{"status": "queued"}` with TTL via `setex`.
4. Consumer processes the message and POSTs result to `/submit-result`.
5. Producer stores the result in Redis (also with TTL).
6. Client polls `/get-result/{request_id}` until `status === "completed"`.

## Configuration (via environment variables)

| Variable | Default | Description |
|----------|---------|-------------|
| `RABBITMQ_HOST` | `rabbitmq` | RabbitMQ hostname |
| `RABBITMQ_USER` | `coderunner` | RabbitMQ username |
| `RABBITMQ_PASS` | — | RabbitMQ password |
| `REDIS_PASSWORD` | — | Redis password |
| `RESULT_TTL_SECONDS` | `1800` | TTL for results in Redis (30 min) |

## RabbitMQ Message Format

```json
{
  "request_id": "req_20241201_143022_123456",
  "code": "print('Hello')",
  "language": "python",
  "input_data": "Alice\n8",
  "user_id": "frontend-user",
  "timestamp": "2024-12-01T14:30:22.123456",
  "status": "submitted"
}
```
