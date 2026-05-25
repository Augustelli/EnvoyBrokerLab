
#  Architecture

## 1. Overview

 is a local architecture lab that simulates a simplified internal traffic platform.

The project is inspired by platform engineering patterns commonly used in large cloud-native organizations, where development teams do not directly configure infrastructure components. Instead, they consume internal APIs that abstract the provisioning and operation of infrastructure capabilities.

In , the infrastructure capability being exposed is HTTP route provisioning.

A user can request a route such as:

```json
{
  "host": "demo.local",
  "prefix": "/",
  "target": "service-a"
}
````

The platform then processes that request asynchronously and updates Envoy, which acts as the data plane.

---

## 2. High-Level Architecture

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

## 3. Component Responsibilities

## 3.1. Service Broker API

The Broker API is the public entry point of the platform.

Its main responsibility is to transform a user request into platform state and an asynchronous operation.

It does not directly configure Envoy.

This is important because a real platform should avoid coupling the user-facing API with the low-level execution mechanism.

Responsibilities:

* Expose a route provisioning API.
* Validate input.
* Store desired route state in PostgreSQL.
* Create operation records.
* Publish operation messages to RabbitMQ.
* Return an accepted response to the user.

Example request:

```bash
curl -X POST http://localhost:8080/routes \
  -H "Content-Type: application/json" \
  -d '{
    "host": "demo.local",
    "prefix": "/",
    "target": "service-a"
  }'
```

Example response:

```json
{
  "status": "accepted",
  "operation_id": 1,
  "route_id": 1,
  "message": "Operation enqueued"
}
```

This response means the operation was accepted, not necessarily completed.

---

## 3.2. PostgreSQL

PostgreSQL is the state store.

It stores both desired state and operation state.

### routes table

The `routes` table represents what the platform wants to exist.

Example:

```text
demo.local / -> service-a
```

This is desired state.

### operations table

The `operations` table represents changes being processed.

Example:

```text
operation_id=1
operation_type=upsert-route
status=completed
```

This provides a simple audit trail.

---

## 3.3. RabbitMQ

RabbitMQ is used to decouple request submission from operation execution.

The Broker API publishes a message to the queue, and the Worker consumes it.

This gives the platform a more realistic architecture because infrastructure operations are often not instantaneous.

They may take time, fail partially or require retries.

Benefits:

* Fast API responses.
* Better failure isolation.
* Worker scalability.
* Backpressure handling.
* Future retry and dead-letter queue support.
* More realistic cloud-platform behavior.

---

## 3.4. Worker

The Worker is the execution component.

It consumes messages from RabbitMQ and triggers reconciliation.

Responsibilities:

* Consume pending operations.
* Mark operations as processing.
* Trigger the Control Plane.
* Mark operations as completed or failed.
* Update route status.

The Worker acts as the bridge between asynchronous intent and actual platform reconciliation.

---

## 3.5. Control Plane

The Control Plane is responsible for translating desired state into Envoy configuration.

It does not receive user-facing route requests directly.

Instead, it reads the desired state from PostgreSQL and generates Envoy configuration files.

Responsibilities:

* Read active routes.
* Generate Envoy LDS configuration.
* Generate Envoy CDS configuration.
* Write dynamic configuration files atomically.
* Expose a reconciliation endpoint.

The current implementation uses filesystem-based dynamic configuration.

A more advanced version could implement an xDS gRPC server.

---

## 3.6. Envoy

Envoy is the data plane.

It receives real traffic and forwards it to backend services.

Responsibilities:

* Listen on port `10000`.
* Match HTTP requests by `Host` header and path prefix.
* Route requests to `service-a` or `service-b`.
* Expose admin endpoints on port `9901`.

Envoy does not decide which routes should exist. It only applies the configuration generated by the Control Plane.

---

## 3.7. Backend Services

The backend services are simple HTTP servers.

They return their own service name, request path and host header.

They are intentionally simple because their purpose is to validate routing behavior.

Backends:

* `service-a`
* `service-b`

---

## 4. Request Lifecycle

## 4.1. Provisioning Flow

```text
1. User sends POST /routes to Broker API.

2. Broker validates the request.

3. Broker inserts or updates the route in PostgreSQL.

4. Broker creates an operation record.

5. Broker publishes a message to RabbitMQ.

6. Worker consumes the message.

7. Worker marks operation as processing.

8. Worker calls Control Plane /reconcile.

9. Control Plane reads active routes from PostgreSQL.

10. Control Plane generates Envoy dynamic configuration.

11. Envoy detects the updated configuration.

12. Worker marks operation as completed.

13. Traffic starts routing to the selected backend.
```

---

## 4.2. Runtime Traffic Flow

```text
1. Client sends request to Envoy.

2. Envoy receives the request on port 10000.

3. Envoy checks the Host header.

4. Envoy matches the route prefix.

5. Envoy selects the configured cluster.

6. Envoy forwards the request to the backend service.

7. Backend service responds.

8. Envoy returns the response to the client.
```

Example:

```bash
curl -H "Host: demo.local" http://localhost:10000/
```

Expected result if the route points to `service-a`:

```json
{
  "service": "service-a",
  "path": "/",
  "host_header": "demo.local"
}
```

---

## 5. Desired State Model

 uses a desired-state model.

The desired state is stored in PostgreSQL. The Control Plane reconciles this state into Envoy configuration.

This approach is similar to the way controllers work in Kubernetes.

The system does not simply run commands. It stores what should exist and then moves the actual system closer to that state.

This allows future improvements such as:

* periodic reconciliation
* drift detection
* failed operation recovery
* config regeneration
* route auditing
* rollback support

---

## 6. Asynchronous Provisioning Model

 intentionally avoids direct synchronous provisioning.

The Broker API does not directly update Envoy.

Instead:

```text
Broker API
  -> PostgreSQL
  -> RabbitMQ
  -> Worker
  -> Control Plane
  -> Envoy
```

This pattern is more realistic for infrastructure platforms because real operations may involve:

* cloud APIs
* retries
* distributed systems
* eventual consistency
* partial failures
* multiple components
* external dependencies

The asynchronous model allows the API to stay responsive while the platform processes changes in the background.

---

## 7. Control Plane / Data Plane Separation

The distinction between control plane and data plane is central to this project.

### Control Plane

Responsible for deciding and configuring.

Includes:

* Broker API
* PostgreSQL
* RabbitMQ
* Worker
* Control Plane service

### Data Plane

Responsible for forwarding real traffic.

Includes:

* Envoy

This separation allows the data plane to remain focused on performance and traffic handling, while the control plane handles state, policy and configuration generation.

---

## 8. Why Envoy?

Envoy is a modern L7 proxy commonly used in cloud-native networking, ingress platforms, API gateways and service meshes.

It is useful for this project because it supports dynamic configuration and can separate its bootstrap configuration from runtime routing configuration.

In this lab, Envoy represents the data plane.

The important point is not only that Envoy can proxy traffic, but that it can be controlled by an external control plane.

---

## 9. Why RabbitMQ?

RabbitMQ is used to model asynchronous infrastructure workflows.

In a cloud provider implementation, this role could be played by:

* AWS SQS
* Google Pub/Sub
* Azure Service Bus
* Kafka
* NATS
* RabbitMQ

For a local Docker Compose demo, RabbitMQ is simple, visual and easy to inspect through its management UI.

---

## 10. Why PostgreSQL?

PostgreSQL provides a simple and familiar state store.

In a real platform, the state store could be:

* DynamoDB
* PostgreSQL
* MySQL
* etcd
* CockroachDB
* Cloud Spanner

In this demo, PostgreSQL is enough to represent desired state and operation history.

---

## 11. Architectural Trade-Offs

### Strengths

* Clear separation of responsibilities.
* Good educational value.
* Easy to run locally.
* Demonstrates real platform engineering concepts.
* Uses asynchronous operation processing.
* Avoids direct coupling between API and proxy.
* Makes desired state explicit.
* Provides basic auditability through operation records.

### Weaknesses

* No authentication or authorization.
* No real xDS gRPC server.
* No retries or DLQ.
* No config validation before apply.
* No rollback support.
* No observability stack.
* Single Envoy instance only.
* Not production-ready.

---

## 12. Evolution Path

A natural evolution path would be:

```text
v0.1 - Local filesystem dynamic config
v0.2 - Add dead-letter queue
v0.3 - Add idempotency keys
v0.4 - Add Prometheus metrics
v0.5 - Add OpenTelemetry traces
v0.6 - Add real xDS gRPC server
v0.7 - Add multiple Envoy instances
v0.8 - Add TLS and rate limiting
v0.9 - Add Kubernetes manifests
v1.0 - Add Gateway API integration
```

---

## 13. Summary

 demonstrates a key platform engineering idea:

> The proxy is only one part of the architecture. The real value is in the control plane that governs how the proxy is configured.

By combining a Broker API, state store, queue, worker, control plane and Envoy, the project shows how a manual infrastructure process can be transformed into a self-service platform workflow.



