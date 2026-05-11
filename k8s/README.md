# Kubernetes examples (producer autoscaling + notes)

These manifests are **templates**: replace image names, namespaces, and `Secret` references for your cluster. They assume you already run **Redis** and **RabbitMQ** (in-cluster or managed) and that the producer image matches `producer/Dockerfile`.

## Producer: SSE and horizontal scale

- The API exposes `GET /stream-result/{request_id}` (Server-Sent Events). Long-lived connections use more memory per client than polling; size pods accordingly.
- `REDIS_HOST` must point to your Redis Service (e.g. `redis.default.svc.cluster.local`).
- After a result is stored, the producer **publishes** to Redis channel `code-result:{request_id}` so any producer replica holding an SSE connection receives the event (no sticky sessions required).
- **Ingress / gateway:** allow long timeouts and disable response buffering for SSE (e.g. Nginx `proxy_read_timeout`, `proxy_buffering off`).

## Environment variables (producer)

| Variable | Description |
|----------|-------------|
| `REDIS_HOST` | Redis hostname (required in k8s; default `redis` in Docker Compose) |
| `REDIS_PASSWORD` | Redis password |
| `RABBITMQ_HOST` | RabbitMQ hostname |
| `RABBITMQ_USER` / `RABBITMQ_PASS` | RabbitMQ credentials |
| `RESULT_TTL_SECONDS` | Redis TTL for job records |
| `SSE_STREAM_TIMEOUT_SECONDS` | Max seconds the SSE stream waits for completion (default `120`) |

## Apply

```bash
kubectl apply -f k8s/producer-deployment.yaml
kubectl apply -f k8s/producer-service.yaml
kubectl apply -f k8s/producer-hpa.yaml
```

Edit `replicas`, resource requests, and the container image before applying.

## Consumer workers (RabbitMQ queue depth)

The **HPA** in `producer-hpa.yaml` scales the **producer** on CPU. Your **language consumers** are better scaled with **KEDA** using a RabbitMQ scaler (queue length), not CPU.

1. Install [KEDA](https://keda.sh/) on the cluster.
2. Adapt `keda-scaledobject-python-consumer.yaml`: set the correct `host`, `queueName` (`python-queue`), and auth (password from Secret).
3. Build and deploy a `python-consumer` image (from `consumer/`) with the same env as Docker Compose, plus `RABBITMQ_HOST` pointing at your RabbitMQ Service.

**Note:** Consumers need access to a **Docker socket** or an alternative execution backend (e.g. Jobs). The stock `docker-compose.yml` mounts `/var/run/docker.sock`; on Kubernetes this requires a privileged/DinD or a different runner design.

## Frontend

Set the API URL at build time:

```bash
NEXT_PUBLIC_API_URL=https://api.example.com
```

## Files

- `producer-deployment.yaml` — Deployment (edit image and env)
- `producer-service.yaml` — ClusterIP Service
- `producer-hpa.yaml` — CPU-based HPA for producer
- `keda-scaledobject-python-consumer.yaml` — example KEDA ScaledObject (requires KEDA + TriggerAuthentication)
