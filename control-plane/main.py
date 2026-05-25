import os
import time
import yaml
import psycopg2

from fastapi import FastAPI

DATABASE_URL = os.getenv("DATABASE_URL")
ENVOY_DYNAMIC_DIR = os.getenv("ENVOY_DYNAMIC_DIR", "/envoy-dynamic")

CDS_PATH = os.path.join(ENVOY_DYNAMIC_DIR, "cds.yaml")
LDS_PATH = os.path.join(ENVOY_DYNAMIC_DIR, "lds.yaml")

VALID_TARGETS = ["service-a", "service-b"]

app = FastAPI(title="Envoy Control Plane")


def get_db():
    return psycopg2.connect(DATABASE_URL)


def get_active_routes():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT host, prefix, target
                FROM routes
                WHERE status IN ('pending', 'provisioning', 'active')
                ORDER BY host, prefix;
                """
            )

            return [
                {
                    "host": row[0],
                    "prefix": row[1],
                    "target": row[2],
                }
                for row in cur.fetchall()
            ]


@app.get("/desired-state")
def desired_state():
    return {
        "routes": get_active_routes()
    }


@app.post("/reconcile")
def reconcile():
    routes = get_active_routes()
    version = str(int(time.time()))

    write_cds(version)
    write_lds(version, routes)

    return {
        "status": "reconciled",
        "version": version,
        "routes": routes,
    }


def write_cds(version: str):
    clusters = []

    for service_name in VALID_TARGETS:
        clusters.append(
            {
                "@type": "type.googleapis.com/envoy.config.cluster.v3.Cluster",
                "name": service_name,
                "connect_timeout": "1s",
                "type": "STRICT_DNS",
                "lb_policy": "ROUND_ROBIN",
                "load_assignment": {
                    "cluster_name": service_name,
                    "endpoints": [
                        {
                            "lb_endpoints": [
                                {
                                    "endpoint": {
                                        "address": {
                                            "socket_address": {
                                                "address": service_name,
                                                "port_value": 5000,
                                            }
                                        }
                                    }
                                }
                            ]
                        }
                    ],
                },
            }
        )

    content = {
        "version_info": version,
        "resources": clusters,
        "type_url": "type.googleapis.com/envoy.config.cluster.v3.Cluster",
    }

    atomic_write_yaml(CDS_PATH, content)


def write_lds(version: str, routes: list[dict]):
    virtual_hosts = []

    hosts = sorted(set(route["host"] for route in routes))

    for host in hosts:
        host_routes = []

        for route in routes:
            if route["host"] == host:
                host_routes.append(
                    {
                        "match": {
                            "prefix": route["prefix"],
                        },
                        "route": {
                            "cluster": route["target"],
                        },
                    }
                )

        virtual_hosts.append(
            {
                "name": host.replace(".", "-"),
                "domains": [host],
                "routes": host_routes,
            }
        )

    if not virtual_hosts:
        virtual_hosts = [
            {
                "name": "default",
                "domains": ["*"],
                "routes": [
                    {
                        "match": {
                            "prefix": "/",
                        },
                        "direct_response": {
                            "status": 404,
                            "body": {
                                "inline_string": "No route provisioned yet\n",
                            },
                        },
                    }
                ],
            }
        ]

    listener = {
        "@type": "type.googleapis.com/envoy.config.listener.v3.Listener",
        "name": "main-listener",
        "address": {
            "socket_address": {
                "address": "0.0.0.0",
                "port_value": 10000,
            }
        },
        "filter_chains": [
            {
                "filters": [
                    {
                        "name": "envoy.filters.network.http_connection_manager",
                        "typed_config": {
                            "@type": "type.googleapis.com/envoy.extensions.filters.network.http_connection_manager.v3.HttpConnectionManager",
                            "stat_prefix": "ingress_http",
                            "route_config": {
                                "name": "local_routes",
                                "virtual_hosts": virtual_hosts,
                            },
                            "http_filters": [
                                {
                                    "name": "envoy.filters.http.router",
                                    "typed_config": {
                                        "@type": "type.googleapis.com/envoy.extensions.filters.http.router.v3.Router"
                                    },
                                }
                            ],
                        },
                    }
                ]
            }
        ],
    }

    content = {
        "version_info": version,
        "resources": [listener],
        "type_url": "type.googleapis.com/envoy.config.listener.v3.Listener",
    }

    atomic_write_yaml(LDS_PATH, content)


def atomic_write_yaml(path: str, content: dict):
    tmp_path = f"{path}.tmp"

    with open(tmp_path, "w") as file:
        yaml.safe_dump(content, file, sort_keys=False)

    os.replace(tmp_path, path)