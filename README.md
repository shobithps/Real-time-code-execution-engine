# Real-time Code Execution Engine

A distributed system to write and run Python, Java, and C++ from a web editor. Built with React, FastAPI, RabbitMQ, Redis, and Docker, it uses a producer-consumer model where code is queued via RabbitMQ, executed in isolated Docker sandbox containers, and results stored in Redis with automatic TTL expiration.

---

## Features

- Write and run code in real time with stdin input support.
- Supports Python, Java, and C++.
- Backend powered by FastAPI, RabbitMQ, and Redis for scalable execution.
- Each code execution runs in an isolated Alpine Linux container with strict resource limits (no network, memory cap, CPU cap, PID limit, read-only filesystem, non-root user).
- Redis persistence (AOF + RDB) with password authentication.
- Input validation, rate limiting, and automatic result expiration via `setex`.
- Frontend built with Next.js and shadcn/ui.
- Fully containerized with Docker Compose.

---

## Architecture

```
Frontend (Next.js)
    │
    ▼  POST /submit-code
Producer (FastAPI)  ──►  RabbitMQ  ──►  Consumers (Python / Java / C++)
    │                     (direct       │
    │                      exchange)    │ spawn isolated Docker containers
    │                                   │ per execution
    ▼  store/fetch results              ▼  POST /submit-result
  Redis  ◄──────────────────────────  Producer
    │
    ▼  GET /get-result/{id}
Frontend (polling)
```

---

## Getting Started

### 1. Set up environment variables

Copy and edit the `.env` file in the project root:

```bash
REDIS_PASSWORD=your_secure_redis_password
RESULT_TTL_SECONDS=1800
RABBITMQ_USER=coderunner
RABBITMQ_PASS=your_secure_rabbitmq_password
```

### 2. Build the execution sandbox images

```bash
docker compose build code-runner-python code-runner-java code-runner-cpp
```

### 3. Start all backend services

```bash
docker compose up --build -d
```

This starts RabbitMQ, Redis, the producer API, and the three language consumers.

### 4. Run the frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

---

## Services

| Service | Port | Description |
|---------|------|-------------|
| RabbitMQ | 5672 / 15672 | Message broker (management UI at :15672) |
| Redis | 6379 | Result store with AOF+RDB persistence |
| Producer | 8000 | FastAPI API server |
| Consumers | — | 3 workers (python, java, cpp) |

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/submit-code` | Submit code for execution (rate limited: 10/min) |
| GET | `/get-result/{request_id}` | Poll for execution result |
| POST | `/submit-result` | Internal: consumers post results here |
| GET | `/health` | Health check (Redis + RabbitMQ status) |
