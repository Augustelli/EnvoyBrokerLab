import json
import os
import time

import pika
import psycopg2
import requests

DATABASE_URL = os.getenv("DATABASE_URL")
RABBITMQ_URL = os.getenv("RABBITMQ_URL")
CONTROL_PLANE_URL = os.getenv("CONTROL_PLANE_URL")

QUEUE_NAME = "platform.operations"


def get_db():
    return psycopg2.connect(DATABASE_URL)


def update_operation(operation_id: int, status: str, error: str | None = None):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE operations
                SET status = %s,
                    error = %s,
                    updated_at = now()
                WHERE id = %s;
                """,
                (status, error, operation_id),
            )


def update_route(route_id: int, status: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE routes
                SET status = %s,
                    updated_at = now()
                WHERE id = %s;
                """,
                (status, route_id),
            )


def delete_route(route_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM routes
                WHERE id = %s;
                """,
                (route_id,),
            )


def rebuild_envoy_config():
    response = requests.post(f"{CONTROL_PLANE_URL}/reconcile", timeout=10)
    response.raise_for_status()
    return response.json()


def handle_message(channel, method, properties, body):
    payload = json.loads(body.decode("utf-8"))

    operation_id = payload["operation_id"]
    route_id = payload["route_id"]
    operation_type = payload["operation_type"]

    print(f"Processing operation={operation_id} type={operation_type} route={route_id}")

    try:
        update_operation(operation_id, "processing")

        if operation_type == "upsert-route":
            update_route(route_id, "provisioning")
            result = rebuild_envoy_config()
            update_route(route_id, "active")

        elif operation_type == "delete-route":
            delete_route(route_id)
            result = rebuild_envoy_config()

        else:
            raise ValueError(f"Unknown operation_type: {operation_type}")

        update_operation(operation_id, "completed")

        print(f"Operation {operation_id} completed. Control plane result: {result}")

        channel.basic_ack(delivery_tag=method.delivery_tag)

    except Exception as exc:
        error = str(exc)
        print(f"Operation {operation_id} failed: {error}")

        update_operation(operation_id, "failed", error=error)

        channel.basic_nack(
            delivery_tag=method.delivery_tag,
            requeue=False,
        )


def main():
    while True:
        try:
            connection = pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
            channel = connection.channel()

            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            channel.basic_qos(prefetch_count=1)

            channel.basic_consume(
                queue=QUEUE_NAME,
                on_message_callback=handle_message,
            )

            print("Worker waiting for messages...")
            channel.start_consuming()

        except Exception as exc:
            print(f"Worker connection failed: {exc}")
            time.sleep(5)


if __name__ == "__main__":
    main()