#  Technical Report

## 1. Executive Summary

 is a local platform engineering lab designed to demonstrate how an internal developer platform can automate HTTP traffic provisioning.

The project simulates a simplified architecture where a user requests a route through a Service Broker API. That request is stored as desired state, processed asynchronously through a message queue, reconciled by a Worker and materialized as dynamic Envoy configuration.

The project is intentionally small enough to run locally with Docker Compose, but it models several important patterns used in cloud-native infrastructure platforms:

- Self-service infrastructure APIs
- Desired state
- Asynchronous provisioning
- Message-driven operations
- Control plane / data plane separation
- Dynamic proxy configuration
- Worker-based reconciliation

The main lesson from the project is that modern infrastructure platforms are not only about running infrastructure components such as proxies, queues or databases. The real value is in the orchestration layer that connects them into a coherent platform.

---

## 2. Problem Statement

In many organizations, exposing a service to users or internal consumers is still a manual process.

A development team may need to request:

- a DNS entry
- a load balancer rule
- a reverse proxy configuration
- a TLS certificate
- health checks
- authentication policies
- rate limiting
- monitoring
- logging
- routing rules

If this is managed manually, several issues appear:

- Infrastructure teams become bottlenecks.
- Changes are slow.
- Configuration becomes inconsistent.
- Human error increases.
- Auditability is limited.
- Rollback is difficult.
- Ownership is unclear.
- The platform does not scale organizationally.

 explores how this type of workflow can be transformed into an internal platform API.

---

## 3. Project Objective

The objective of  is to create a functional local demo where traffic provisioning follows this pattern:

```text
Intent
  -> Desired State
    -> Async Operation
      -> Worker
        -> Reconciliation
          -> Control Plane
            -> Data Plane
````

Instead of manually editing Envoy configuration, the user sends an intent to a Broker API.

Example:

```json
{
  "host": "demo.local",
  "prefix": "/",
  "target": "service-a"
}
```

The platform then processes the request and updates Envoy dynamically.

---

## 4. Architecture

 contains the following components:

| Component             | Responsibility                              |
| --------------------- | ------------------------------------------- |
| Broker API            | Receives user intent and creates operations |
| PostgreSQL            | Stores desired state and operation history  |
| RabbitMQ              | Decouples API requests from execution       |
| Worker                | Processes queued operations                 |
| Control Plane         | Generates Envoy dynamic configuration       |
| Envoy                 | Routes real HTTP traffic                    |
| service-a / service-b | Demo backend services                       |

---

## 5. Component Analysis

## 5.1. Broker API

The Broker API is the user-facing entry point.

It provides a self-service interface for route provisioning.

Its role is similar to a simplified Service Broker. It does not expose low-level infrastructure details to the user. Instead, it exposes a higher-level intent.

Example user intent:

```text
Expose demo.local and route it to service-a.
```

The Broker API translates that into:

* a route record
* an operation record
* a message in RabbitMQ

This separation is important because the Broker API should not be responsible for all provisioning details.

It should validate and register intent, not directly mutate the data plane.

---

## 5.2. PostgreSQL as Desired State Store

PostgreSQL stores what should exist.

The key concept here is desired state.

The platform does not rely only on transient API calls. It stores the expected configuration in a database.

This provides several benefits:

* state can be inspected
* operations can be audited
* reconciliation can be repeated
* failed changes can be diagnosed
* the control plane can regenerate configuration from source of truth

The `routes` table represents desired traffic routes.

The `operations` table represents change lifecycle.

---

## 5.3. RabbitMQ as Operation Queue

RabbitMQ introduces asynchronous behavior.

This is important because infrastructure operations are rarely instantaneous in real systems.

A platform may need to call cloud APIs, wait for resources, update proxies, validate configuration and handle partial failures.

By introducing a queue,  separates:

```text
request acceptance
```

from:

```text
operation execution
```

The Broker API returns quickly, while the Worker processes the actual change.

This makes the architecture more realistic and extensible.

---

## 5.4. Worker as Execution Layer

The Worker consumes jobs from RabbitMQ and triggers reconciliation.

It updates operation status during the lifecycle:

```text
pending -> processing -> completed
```

or:

```text
pending -> processing -> failed
```

The Worker is the component that bridges asynchronous messages and actual platform changes.

In a production-grade system, this component would likely include:

* retry logic
* exponential backoff
* dead-letter queue handling
* idempotency
* structured logs
* metrics
* tracing
* more robust error classification

---

## 5.5. Control Plane

The Control Plane is responsible for configuration generation.

It reads the desired state from PostgreSQL and generates Envoy dynamic configuration.

This is one of the most important parts of the project.

The Control Plane owns the translation from high-level platform intent to low-level proxy configuration.

Example:

High-level intent:

```json
{
  "host": "demo.local",
  "prefix": "/",
  "target": "service-a"
}
```

Generated proxy behavior:

```text
Requests with Host demo.local and path / should be routed to the Envoy cluster service-a.
```

This is a simplified version of what real infrastructure control planes do.

---

## 5.6. Envoy as Data Plane

Envoy is responsible for handling real traffic.

It receives requests, matches routes and forwards traffic to the appropriate backend service.

The important architectural idea is that Envoy is not the platform. Envoy is the execution engine for traffic.

The platform is the combination of:

* API
* state
* queue
* worker
* control plane
* proxy

This distinction is critical in platform engineering.

---

## 6. Request Flow

## 6.1. Route Provisioning Flow

```text
User
  -> Broker API
    -> PostgreSQL
    -> RabbitMQ
      -> Worker
        -> Control Plane
          -> Envoy config
            -> Envoy reloads dynamic config
```

Detailed flow:

1. The user sends a route request to the Broker API.
2. The Broker API validates the request.
3. The Broker API writes the desired route to PostgreSQL.
4. The Broker API creates an operation record.
5. The Broker API publishes a job to RabbitMQ.
6. The Worker consumes the job.
7. The Worker marks the operation as processing.
8. The Worker calls the Control Plane reconciliation endpoint.
9. The Control Plane reads routes from PostgreSQL.
10. The Control Plane generates Envoy dynamic configuration.
11. Envoy detects and applies the configuration.
12. The Worker marks the operation as completed.
13. Traffic is routed to the configured backend.

---

## 6.2. Runtime Traffic Flow

```text
Client
  -> Envoy
    -> service-a or service-b
```

Detailed flow:

1. A client sends an HTTP request to Envoy.
2. Envoy checks the `Host` header.
3. Envoy checks the request path.
4. Envoy matches the configured route.
5. Envoy forwards the request to the configured backend cluster.
6. The backend responds.
7. Envoy returns the response to the client.

---

## 7. Design Principles

## 7.1. Self-Service

The user interacts with an API instead of manually editing infrastructure.

This is one of the main ideas behind internal developer platforms.

The platform exposes a controlled interface and hides implementation details.

---

## 7.2. Separation of Responsibilities

Each component has a specific role.

The Broker API receives intent.

PostgreSQL stores state.

RabbitMQ transports operations.

The Worker processes changes.

The Control Plane generates configuration.

Envoy handles traffic.

This reduces coupling and makes the system easier to reason about.

---

## 7.3. Desired State

 stores the intended platform state and reconciles from it.

This makes the system more robust than direct command execution.

Desired state allows future features such as:

* periodic reconciliation
* drift detection
* audit trails
* rollback
* disaster recovery
* config regeneration

---

## 7.4. Asynchronous Processing

The platform does not apply changes synchronously from the user request.

This models how real infrastructure systems work.

Asynchronous processing allows:

* retries
* backpressure
* better failure isolation
* long-running operations
* independent scaling of workers

---

## 7.5. Control Plane / Data Plane Separation

The Control Plane decides and configures.

The Data Plane forwards traffic.

This separation is used in many systems:

* Kubernetes
* service meshes
* API gateways
* ingress controllers
* cloud load balancers
* SDN platforms

 makes this pattern visible in a small local environment.

---

## 8. Strengths of the Architecture

 has several strengths as an educational and portfolio project:

* It is easy to run locally.
* It demonstrates real architecture patterns.
* It uses multiple interacting components.
* It separates API, state, queue, worker, control plane and data plane.
* It shows asynchronous infrastructure provisioning.
* It demonstrates dynamic proxy configuration.
* It provides a foundation for future improvements.
* It is suitable for explaining platform engineering in interviews.

---

## 9. Limitations

 is intentionally simplified.

The current version does not include:

* authentication
* authorization
* RBAC
* tenant isolation
* TLS
* certificate management
* real xDS gRPC
* retries with backoff
* dead-letter queues
* config validation before applying
* multi-proxy rollout
* canary configuration deployment
* observability stack
* production security hardening
* Kubernetes-native deployment

These limitations are acceptable because the project is designed as a local architecture demo.

---

## 10. Real-World Mapping

 can be mapped to a larger cloud architecture like this:

|           | Real-World Equivalent                             |
| --------------------- | ------------------------------------------------- |
| Broker API            | Internal Developer Platform API                   |
| PostgreSQL            | DynamoDB, Cloud SQL, etcd or internal state store |
| RabbitMQ              | SQS, Pub/Sub, Kafka, NATS or Azure Service Bus    |
| Worker                | Provisioning controller or reconciler             |
| Control Plane         | Envoy xDS control plane or ingress controller     |
| Envoy                 | Edge proxy, API gateway or service mesh proxy     |
| service-a / service-b | Real application services                         |

This makes the project useful for learning how larger platforms are structured.


---

## 11. Conclusion

 demonstrates that a traffic management platform is not only about running a proxy.

The most important part is the system that controls the proxy:

```text
API
  -> State
    -> Queue
      -> Worker
        -> Control Plane
          -> Data Plane
```

This architecture shows how platform engineering can turn manual infrastructure operations into self-service workflows.

The project is intentionally small, but the concepts behind it are applicable to real cloud platforms, internal developer platforms, ingress systems, service meshes and edge traffic management architectures.