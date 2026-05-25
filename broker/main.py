import json
import os
import psycopg2
import pika

from typing import Literal
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

DATABASE_URL = os.getenv("DATABASE_URL")
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

QUEUE_NAME = "platform.operations"

app = FastAPI(title="Service Broker API")


class RouteRequest(BaseModel):
    host: str = Field(..., examples=["demo.local"])
    prefix: str = Field("/", examples=["/"])
    target: Literal["service-a", "service-b"]


def get_db():
    return psycopg2.connect(DATABASE_URL)


def publish_job(payload: dict):
    connection = pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE_NAME, durable=True)

    channel.basic_publish(
        exchange="",
        routing_key=QUEUE_NAME,
        body=json.dumps(payload).encode("utf-8"),
        properties=pika.BasicProperties(
            delivery_mode=2,
            content_type="application/json",
        ),
    )

    connection.close()


@app.get("/catalog")
def catalog():
    return {
        "services": [
            {
                "name": "edge-route",
                "description": "Expose HTTP traffic through Envoy",
                "plans": [
                    {"name": "dev"},
                    {"name": "prod-like"},
                ],
            }
        ],
        "targets": ["service-a", "service-b"],
    }


@app.post("/routes")
def provision_route(request: RouteRequest):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO routes(host, prefix, target, status, updated_at)
                VALUES (%s, %s, %s, 'pending', now())
                ON CONFLICT(host, prefix)
                DO UPDATE SET
                    target = EXCLUDED.target,
                    status = 'pending',
                    updated_at = now()
                RETURNING id;
                """,
                (request.host, request.prefix, request.target),
            )

            route_id = cur.fetchone()[0]

            cur.execute(
                """
                INSERT INTO operations(route_id, operation_type, status)
                VALUES (%s, 'upsert-route', 'pending')
                RETURNING id;
                """,
                (route_id,),
            )

            operation_id = cur.fetchone()[0]

    publish_job(
        {
            "operation_id": operation_id,
            "route_id": route_id,
            "operation_type": "upsert-route",
        }
    )

    return {
        "status": "accepted",
        "operation_id": operation_id,
        "route_id": route_id,
        "message": "Operation enqueued",
    }


@app.delete("/routes")
def delete_route(host: str, prefix: str = "/"):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id FROM routes
                WHERE host = %s AND prefix = %s;
                """,
                (host, prefix),
            )

            row = cur.fetchone()

            if not row:
                raise HTTPException(status_code=404, detail="Route not found")

            route_id = row[0]

            cur.execute(
                """
                UPDATE routes
                SET status = 'deleting', updated_at = now()
                WHERE id = %s;
                """,
                (route_id,),
            )

            cur.execute(
                """
                INSERT INTO operations(route_id, operation_type, status)
                VALUES (%s, 'delete-route', 'pending')
                RETURNING id;
                """,
                (route_id,),
            )

            operation_id = cur.fetchone()[0]

    publish_job(
        {
            "operation_id": operation_id,
            "route_id": route_id,
            "operation_type": "delete-route",
        }
    )

    return {
        "status": "accepted",
        "operation_id": operation_id,
        "route_id": route_id,
        "message": "Delete operation enqueued",
    }


@app.get("/routes")
def list_routes():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, host, prefix, target, status, created_at, updated_at
                FROM routes
                ORDER BY id;
                """
            )

            rows = cur.fetchall()

    return {
        "routes": [
            {
                "id": row[0],
                "host": row[1],
                "prefix": row[2],
                "target": row[3],
                "status": row[4],
                "created_at": row[5],
                "updated_at": row[6],
            }
            for row in rows
        ]
    }


@app.get("/operations")
def list_operations():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, route_id, operation_type, status, error, created_at, updated_at
                FROM operations
                ORDER BY id DESC;
                """
            )

            rows = cur.fetchall()

    return {
        "operations": [
            {
                "id": row[0],
                "route_id": row[1],
                "operation_type": row[2],
                "status": row[3],
                "error": row[4],
                "created_at": row[5],
                "updated_at": row[6],
            }
            for row in rows
        ]
    }