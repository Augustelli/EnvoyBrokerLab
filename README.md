# Local Platform Engineering Lab: Async Route Provisioning with Envoy

This demo proyect is a local platform engineering lab that simulates how an internal developer platform can provision HTTP routes asynchronously and update an Envoy data plane through a control-plane component.

The project is designed as a functional architecture demo for learning and showcasing concepts such as:

- Service Broker APIs
- Control Plane / Data Plane separation
- Desired State management
- Asynchronous provisioning
- Message queues
- Workers and reconciliation
- Envoy dynamic configuration
- Internal Developer Platforms
- Platform Engineering
- Cloud architecture patterns

The main idea behind  is simple:

> Instead of manually editing proxy configuration, a user declares an intent through an API. The platform persists that intent, processes it asynchronously and reconciles the data plane configuration.

---

## Project Goal

The goal of  is to demonstrate how modern cloud platforms can abstract infrastructure operations behind self-service APIs.

In this lab, a user can request something like:

```json
{
  "host": "demo.local",
  "prefix": "/",
  "target": "service-a"
}
````

Then the platform takes care of the rest:

1. The Broker API receives the request.
2. The route is stored as desired state in PostgreSQL.
3. A provisioning operation is published to RabbitMQ.
4. A Worker consumes the operation.
5. The Control Plane reads the desired state.
6. The Control Plane generates dynamic Envoy configuration.
7. Envoy updates its routing behavior.
8. Traffic starts flowing to the selected backend service.

This project is not meant to be production-ready. It is a learning-oriented, portfolio-friendly architecture lab.

---

## Architecture Overview

```text
┌──────────────────────┐
│ Developer / Consumer │
│ curl / Postman       │
└──────────┬───────────┘
           │
           ▼
┌──────────────────────┐
│ Service Broker API   │
│ FastAPI              │
└──────────┬───────────┘
           │
           ├─────────────────────┐
           ▼                     ▼
┌──────────────────┐     ┌──────────────────┐
│ PostgreSQL        │     │ RabbitMQ          │
│ Desired State     │     │ Async Operations  │
└──────────────────┘     └─────────┬────────┘
                                    │
                                    ▼
                          ┌──────────────────┐
                          │ Worker           │
                          │ Reconciler Job   │
                          └─────────┬────────┘
                                    │
                                    ▼
                          ┌──────────────────┐
                          │ Control Plane    │
                          │ Envoy Config Gen │
                          └─────────┬────────┘
                                    │
                                    ▼
                          ┌──────────────────┐
                          │ Envoy            │
                          │ Data Plane       │
                          └─────────┬────────┘
                                    │
                 ┌──────────────────┴──────────────────┐
                 ▼                                     ▼
          ┌──────────────┐                      ┌──────────────┐
          │ service-a    │                      │ service-b    │
          └──────────────┘                      └──────────────┘
```

---

## Components

### Broker API

The Broker API is the entry point of the platform.

It receives route provisioning requests and translates them into desired state and asynchronous operations.

Responsibilities:

* Expose a self-service API.
* Validate route requests.
* Persist desired state in PostgreSQL.
* Create operation records.
* Publish jobs to RabbitMQ.
* Return an accepted operation response to the user.

The Broker API does not modify Envoy directly. This is intentional. It keeps the API layer separated from the execution layer.

---

### PostgreSQL

PostgreSQL acts as the desired state store.

It stores:

* Routes that should exist.
* Operation history.
* Current status of each route.
* Current status of each provisioning operation.

Conceptually:

```text
routes      = what should exist
operations  = what is being processed
```

This allows the system to distinguish between declared intent and execution progress.

---

### RabbitMQ

RabbitMQ is used as the asynchronous operation queue.

It decouples the Broker API from the Worker.

Benefits:

* The API can respond quickly.
* Operations can be processed asynchronously.
* Workers can be scaled independently.
* Failures can be isolated.
* Retries and dead-letter queues can be added later.
* The system can handle backpressure more cleanly.

RabbitMQ plays the same conceptual role that a queue such as AWS SQS could play in a cloud-native architecture.

---

### Worker

The Worker consumes operations from RabbitMQ.

Responsibilities:

* Consume pending jobs.
* Mark operations as processing.
* Trigger the Control Plane reconciliation process.
* Mark operations as completed or failed.
* Update route status.

The Worker represents the execution layer of the platform.

---

### Control Plane

The Control Plane is responsible for translating desired state into Envoy configuration.

Responsibilities:

* Read active routes from PostgreSQL.
* Generate Envoy dynamic configuration.
* Write LDS/CDS files for Envoy.
* Materialize platform intent into proxy configuration.

In this project, the Control Plane uses Envoy filesystem-based dynamic configuration.

In a more advanced implementation, this component could evolve into a real xDS gRPC server.

---

### Envoy

Envoy acts as the data plane.

Responsibilities:

* Receive incoming HTTP traffic.
* Match requests by host and path.
* Route traffic to the correct backend service.
* Expose admin endpoints for inspection.

Envoy does not own the platform logic. It only executes configuration generated by the Control Plane.

---

### Backend Services

The project includes two simple backend services:

* `service-a`
* `service-b`

They are used to validate dynamic routing behavior.

Each service returns its own name in the HTTP response so it is easy to verify which backend received the request.

---

## Control Plane vs Data Plane

One of the most important architectural ideas in this project is the separation between control plane and data plane.

### Control Plane

The control plane is responsible for decisions and configuration.

In , the control plane includes:

* Broker API
* PostgreSQL
* RabbitMQ
* Worker
* Control Plane service

It handles:

* User intent
* Validation
* Desired state
* Asynchronous operations
* Reconciliation
* Configuration generation

### Data Plane

The data plane is responsible for real traffic.

In , the data plane is:

* Envoy

It handles:

* HTTP requests
* Routing
* Forwarding traffic
* Applying generated configuration

This separation is common in modern cloud infrastructure, service meshes, ingress platforms and internal developer platforms.

---

## Running the Project

Start all services:

```bash
docker compose up --build
```

The following services will be available:

| Component           | URL                      |
| ------------------- | ------------------------ |
| Broker API          | `http://localhost:8080`  |
| Control Plane       | `http://localhost:8090`  |
| Envoy Proxy         | `http://localhost:10000` |
| Envoy Admin         | `http://localhost:9901`  |
| RabbitMQ Management | `http://localhost:15672` |
| service-a           | `http://localhost:5001`  |
| service-b           | `http://localhost:5002`  |

RabbitMQ credentials:

```text
user: guest
password: guest
```

---

## Provision a Route

Create a route from `demo.local` to `service-a`:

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

The route is not applied directly by the Broker API. The request creates an operation that is later processed by the Worker.

---

## Test the Route Through Envoy

Send traffic through Envoy:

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

## Change the Route Dynamically

Update the route so `demo.local` points to `service-b`:

```bash
curl -X POST http://localhost:8080/routes \
  -H "Content-Type: application/json" \
  -d '{
    "host": "demo.local",
    "prefix": "/",
    "target": "service-b"
  }'
```

Test again:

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

Envoy should update its routing behavior without being manually edited or restarted.

---

## Delete a Route

```bash
curl -X DELETE "http://localhost:8080/routes?host=demo.local&prefix=/"
```

Then test:

```bash
curl -H "Host: demo.local" http://localhost:10000/
```

Expected response:

```text
No route provisioned yet
```

---

## Useful API Endpoints

### Broker API

```text
GET    /catalog
GET    /routes
GET    /operations
POST   /routes
DELETE /routes?host=demo.local&prefix=/
```

Examples:

```bash
curl http://localhost:8080/catalog
curl http://localhost:8080/routes
curl http://localhost:8080/operations
```

---

### Control Plane

```text
GET  /desired-state
POST /reconcile
```

Examples:

```bash
curl http://localhost:8090/desired-state
curl -X POST http://localhost:8090/reconcile
```

---

### Envoy Admin

```text
GET /listeners
GET /clusters
GET /stats
```

Examples:

```bash
curl http://localhost:9901/listeners
curl http://localhost:9901/clusters
curl http://localhost:9901/stats
```

---

## Inspect PostgreSQL

Open a PostgreSQL shell:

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

---

## Inspect RabbitMQ

Open RabbitMQ Management:

```text
http://localhost:15672
```

Credentials:

```text
guest / guest
```

Look for the queue:

```text
platform.operations
```

You can inspect:

* queued messages
* unacked messages
* publish rate
* delivery rate
* ack rate

---

## Mapping to Real Cloud Architecture

| Real Architecture Concept |  Component          |
| ------------------------- | ------------------------------- |
| Open Service Broker       | Broker API                      |
| State Store / DynamoDB    | PostgreSQL                      |
| Message Queue / SQS       | RabbitMQ                        |
| Provisioning Worker       | Worker                          |
| Envoy Control Plane       | Control Plane                   |
| xDS / Dynamic Config      | Envoy filesystem dynamic config |
| Edge Proxy Fleet          | Envoy                           |
| Application Services      | service-a / service-b           |
| Cloud Infrastructure      | Docker Compose                  |

---

## What This Project Demonstrates

 demonstrates that a traffic platform is not only about running a proxy.

The real architectural value is in the platform around the proxy:

```text
Intent
  → Desired State
    → Async Operation
      → Worker
        → Reconciliation
          → Control Plane
            → Data Plane
```

This pattern is useful for understanding:

* Internal Developer Platforms
* Platform Engineering
* Service Broker patterns
* Infrastructure automation
* Dynamic proxy configuration
* Event-driven infrastructure workflows
* Cloud-native traffic management

---

## Limitations

 is a local learning project. It is not production-ready.

Current limitations:

* No authentication.
* No authorization.
* No tenant isolation.
* No TLS termination.
* No real xDS gRPC server.
* No dead-letter queue.
* No retry policy with exponential backoff.
* No rollback mechanism.
* No config validation before apply.
* No Prometheus metrics.
* No OpenTelemetry tracing.
* No multi-Envoy fleet.
* No canary rollout for configuration changes.
* No Kubernetes deployment.
* No Gateway API integration.

---

## License

This project is intended for educational and portfolio purposes.

You may use it as a base to experiment with platform engineering and cloud architecture patterns.
