# Local Demo Guide

This document explains how to run and test  locally.

---

## 1. Requirements

You need:

- Docker
- Docker Compose
- curl
- A terminal

Optional:

- Postman
- HTTPie
- psql client
- jq

---

## 2. Start the Environment

From the root of the repository, run:

```bash
docker compose up --build
````

This will start:

* PostgreSQL
* RabbitMQ
* Broker API
* Worker
* Control Plane
* Envoy
* service-a
* service-b

---

## 3. Validate Services

Check the Broker API:

```bash
curl http://localhost:8080/catalog
```

Check the Control Plane:

```bash
curl http://localhost:8090/desired-state
```

Check Envoy Admin:

```bash
curl http://localhost:9901/listeners
```

Check service-a directly:

```bash
curl http://localhost:5001/
```

Check service-b directly:

```bash
curl http://localhost:5002/
```

---

## 4. Test Envoy Before Provisioning

Before creating a route, Envoy should return a default response.

```bash
curl -H "Host: demo.local" http://localhost:10000/
```

Expected response:

```text
No route provisioned yet
```

This means Envoy is running but no dynamic route has been provisioned.

---

## 5. Provision a Route to service-a

Create a route:

```bash
curl -X POST http://localhost:8080/routes \
  -H "Content-Type: application/json" \
  -d '{
    "host": "demo.local",
    "prefix": "/",
    "target": "service-a"
  }'
```

Expected response:

```json
{
  "status": "accepted",
  "operation_id": 1,
  "route_id": 1,
  "message": "Operation enqueued"
}
```

The route request has been accepted and queued.

---

## 6. Check Operations

```bash
curl http://localhost:8080/operations
```

You should see an operation with status:

```text
completed
```

If the Worker has not processed it yet, you may briefly see:

```text
pending
```

or:

```text
processing
```

---

## 7. Check Desired State

```bash
curl http://localhost:8090/desired-state
```

Expected result:

```json
{
  "routes": [
    {
      "host": "demo.local",
      "prefix": "/",
      "target": "service-a"
    }
  ]
}
```

---

## 8. Test Routing Through Envoy

```bash
curl -H "Host: demo.local" http://localhost:10000/
```

Expected response:

```json
{
  "service": "service-a",
  "path": "/",
  "host_header": "demo.local",
  "container_hostname": "..."
}
```

---

## 9. Change Route to service-b

```bash
curl -X POST http://localhost:8080/routes \
  -H "Content-Type: application/json" \
  -d '{
    "host": "demo.local",
    "prefix": "/",
    "target": "service-b"
  }'
```

Then test again:

```bash
curl -H "Host: demo.local" http://localhost:10000/
```

Expected response:

```json
{
  "service": "service-b",
  "path": "/",
  "host_header": "demo.local",
  "container_hostname": "..."
}
```

This demonstrates dynamic routing changes through the platform workflow.

---

## 10. Delete the Route

```bash
curl -X DELETE "http://localhost:8080/routes?host=demo.local&prefix=/"
```

Test again:

```bash
curl -H "Host: demo.local" http://localhost:10000/
```

Expected response:

```text
No route provisioned yet
```

---

## 11. Inspect RabbitMQ

Open:

```text
http://localhost:15672
```

Credentials:

```text
guest / guest
```

Go to the Queues section and inspect:

```text
platform.operations
```

Useful metrics:

* Ready messages
* Unacked messages
* Total messages
* Publish rate
* Deliver rate
* Ack rate

---

## 12. Inspect PostgreSQL

Open a psql shell:

```bash
docker exec -it demo-postgres psql -U platform -d platform
```

List routes:

```sql
SELECT * FROM routes;
```

List operations:

```sql
SELECT * FROM operations ORDER BY id DESC;
```

Exit:

```sql
\q
```

---

## 13. Inspect Envoy

List listeners:

```bash
curl http://localhost:9901/listeners
```

List clusters:

```bash
curl http://localhost:9901/clusters
```

Inspect stats:

```bash
curl http://localhost:9901/stats
```

Filter HTTP stats:

```bash
curl http://localhost:9901/stats | grep ingress_http
```

---

## 14. Demo Script

This is a short script that can be used during a presentation.

```bash
# 1. Check initial state
curl -H "Host: demo.local" http://localhost:10000/

# 2. Provision route to service-a
curl -X POST http://localhost:8080/routes \
  -H "Content-Type: application/json" \
  -d '{"host":"demo.local","prefix":"/","target":"service-a"}'

# 3. Check operations
curl http://localhost:8080/operations

# 4. Test route
curl -H "Host: demo.local" http://localhost:10000/

# 5. Change route to service-b
curl -X POST http://localhost:8080/routes \
  -H "Content-Type: application/json" \
  -d '{"host":"demo.local","prefix":"/","target":"service-b"}'

# 6. Test route again
curl -H "Host: demo.local" http://localhost:10000/

# 7. Delete route
curl -X DELETE "http://localhost:8080/routes?host=demo.local&prefix=/"

# 8. Test default response
curl -H "Host: demo.local" http://localhost:10000/
```

---

## 15. What to Observe

During the demo, observe:

1. The Broker API returns `accepted`, not `completed`.
2. RabbitMQ receives an operation message.
3. The Worker consumes the message.
4. PostgreSQL stores both routes and operations.
5. The Control Plane generates Envoy config.
6. Envoy routes traffic without being manually edited.
7. The backend response changes from `service-a` to `service-b`.

---

## 16. Troubleshooting

### Envoy still returns 404

Check that the route exists:

```bash
curl http://localhost:8080/routes
```

Check operation status:

```bash
curl http://localhost:8080/operations
```

Trigger reconciliation manually:

```bash
curl -X POST http://localhost:8090/reconcile
```

---

### Worker is not processing messages

Check Worker logs:

```bash
docker logs demo-worker
```

Check RabbitMQ:

```text
http://localhost:15672
```

---

### PostgreSQL is not initialized

Recreate the environment:

```bash
docker compose down -v
docker compose up --build
```

Warning: this deletes local PostgreSQL data.

---

### Envoy cannot find dynamic config

Check that these files exist:

```text
envoy/dynamic/cds.yaml
envoy/dynamic/lds.yaml
```

Check Envoy logs:

```bash
docker logs demo-envoy
```

---

## 17. Clean Up

Stop the environment:

```bash
docker compose down
```

Stop and remove volumes:

```bash
docker compose down -v
```

````