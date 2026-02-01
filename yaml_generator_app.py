import streamlit as st
import yaml

st.set_page_config(
    page_title="Envoy Rate Limit YAML Generator",
    layout="wide",
)

st.title("Envoy Rate-Limit Proxy – YAML Generator")

st.markdown("""
This tool generates an Envoy **static_resources** configuration that matches
the exact behavior tested locally with Docker + Envoy.

Defaults are intentionally pre-filled to produce **the same YAML semantics**
as the working example:
- `/images` → 300 requests / minute
- `/metadata` → 20 requests / minute
- `/users/metadata` → 50 requests / hour
""")

# -------------------------
# Listener defaults
# -------------------------
st.header("Listener (Envoy)")

listen_port = st.number_input(
    "Listen port",
    value=8080,
    help="Port Envoy listens on"
)

# -------------------------
# Route configuration
# -------------------------
st.header("Routes")

routes = []

default_routes = [
    {
        "path": "/images",
        "host": "backend",
        "port": 5000,
        "rate": 300,
        "interval": 60,
    },
    {
        "path": "/metadata",
        "host": "backend",
        "port": 5000,
        "rate": 20,
        "interval": 60,
    },
    {
        "path": "/users/metadata",
        "host": "backend",
        "port": 5000,
        "rate": 50,
        "interval": 3600,
    },
]

for i, d in enumerate(default_routes):
    st.subheader(f"Route {i + 1}")

    path = st.text_input(
        "Path prefix",
        value=d["path"],
        key=f"path_{i}",
    )

    upstream_host = st.text_input(
        "Upstream host",
        value=d["host"],
        key=f"host_{i}",
    )

    upstream_port = st.number_input(
        "Upstream port",
        value=d["port"],
        key=f"port_{i}",
    )

    rate = st.number_input(
        "Requests per window",
        value=d["rate"],
        key=f"rate_{i}",
    )

    interval = st.selectbox(
        "Window size",
        options=[60, 3600],
        index=0 if d["interval"] == 60 else 1,
        format_func=lambda x: "60 seconds (minute)" if x == 60 else "3600 seconds (hour)",
        key=f"interval_{i}",
    )

    routes.append(
        {
            "path": path,
            "host": upstream_host,
            "port": upstream_port,
            "rate": rate,
            "interval": interval,
        }
    )

# -------------------------
# Generate YAML
# -------------------------
if st.button("Generate Envoy YAML"):
    envoy = {
        "static_resources": {
            "listeners": [
                {
                    "name": "http_listener",
                    "address": {
                        "socket_address": {
                            "address": "0.0.0.0",
                            "port_value": listen_port,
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
                                            "name": "routes",
                                            "virtual_hosts": [
                                                {
                                                    "name": "backend",
                                                    "domains": ["*"],
                                                    "routes": [],
                                                }
                                            ],
                                        },
                                        "http_filters": [
                                            {
                                                "name": "envoy.filters.http.local_ratelimit",
                                                "typed_config": {
                                                    "@type": "type.googleapis.com/envoy.extensions.filters.http.local_ratelimit.v3.LocalRateLimit",
                                                    "stat_prefix": "global_rl",
                                                    "filter_enabled": {
                                                        "default_value": {
                                                            "numerator": 100,
                                                            "denominator": "HUNDRED",
                                                        }
                                                    },
                                                    "filter_enforced": {
                                                        "default_value": {
                                                            "numerator": 100,
                                                            "denominator": "HUNDRED",
                                                        }
                                                    },
                                                },
                                            },
                                            {
                                                "name": "envoy.filters.http.router",
                                                "typed_config": {
                                                    "@type": "type.googleapis.com/envoy.extensions.filters.http.router.v3.Router"
                                                },
                                            },
                                        ],
                                    },
                                }
                            ]
                        }
                    ],
                }
            ],
            "clusters": [],
        }
    }

    vhost_routes = (
        envoy["static_resources"]["listeners"][0]["filter_chains"][0]["filters"][0]
        ["typed_config"]["route_config"]["virtual_hosts"][0]["routes"]
    )

    clusters = {}

    for r in routes:
        stat_prefix = r["path"].strip("/").replace("/", "_") + "_rl"

        vhost_routes.append(
            {
                "match": {"prefix": r["path"]},
                "route": {"cluster": r["host"]},
                "typed_per_filter_config": {
                    "envoy.filters.http.local_ratelimit": {
                        "@type": "type.googleapis.com/envoy.extensions.filters.http.local_ratelimit.v3.LocalRateLimit",
                        "stat_prefix": stat_prefix,
                        "filter_enabled": {
                            "default_value": {
                                "numerator": 100,
                                "denominator": "HUNDRED",
                            }
                        },
                        "filter_enforced": {
                            "default_value": {
                                "numerator": 100,
                                "denominator": "HUNDRED",
                            }
                        },
                        "token_bucket": {
                            "max_tokens": r["rate"],
                            "tokens_per_fill": r["rate"],
                            "fill_interval": f"{r['interval']}s",
                        },
                    }
                },
            }
        )

        if r["host"] not in clusters:
            clusters[r["host"]] = {
                "name": r["host"],
                "connect_timeout": "5s",
                "type": "logical_dns",
                "lb_policy": "round_robin",
                "load_assignment": {
                    "cluster_name": r["host"],
                    "endpoints": [
                        {
                            "lb_endpoints": [
                                {
                                    "endpoint": {
                                        "address": {
                                            "socket_address": {
                                                "address": r["host"],
                                                "port_value": r["port"],
                                            }
                                        }
                                    }
                                }
                            ]
                        }
                    ],
                },
            }

    envoy["static_resources"]["clusters"] = list(clusters.values())

    yaml_out = yaml.dump(envoy, sort_keys=False)
    st.code(yaml_out, language="yaml")
