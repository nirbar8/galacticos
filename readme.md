# Envoy HTTP Rate-Limit Proxy

## Purpose

This component is a **stateless HTTP reverse proxy** based on Envoy.
It provides **path-based routing** and **per-route rate limiting** for internal services.

It is intended to be deployed **in front of services that do not implement rate limiting themselves**.

---

## What This Proxy Does

- Listens on a single HTTP port
- Matches incoming requests by URL path prefix
- Forwards requests to upstream services
- Enforces per-route request rate limits
- Immediately returns `HTTP 429` when a limit is exceeded

---

## What This Proxy Does NOT Do

- No authentication
- No request modification
- No retries
- No queuing
- No buffering beyond normal HTTP streaming

---

## High-Level Flow

Client
→ Envoy Listener
→ Route match
→ Rate limit check
→ Forward to upstream cluster

If the rate limit check fails, the request is rejected **before** contacting the upstream.

---

## Envoy Configuration Structure

Envoy configuration is **fully declarative** and validated at startup.
If the configuration is invalid, Envoy **refuses to start**.

Main top-level sections used here:

- `static_resources.listeners`
- `static_resources.clusters`

---

## Listener

```yaml
listeners:
  - name: http_listener
    address:
      socket_address:
        address: 0.0.0.0
        port_value: 8080
```

### Meaning

- Defines where Envoy listens for incoming traffic
- 0.0.0.0 binds to all interfaces
- port_value is the exposed HTTP port

## HttpConnectionManager

```yaml
name: envoy.filters.network.http_connection_manager
typed_config:
  "@type": type.googleapis.com/envoy.extensions.filters.network.http_connection_manager.v3.HttpConnectionManager
  stat_prefix: ingress_http
```

### Meaning

- Core HTTP engine inside Envoy
- Parses HTTP requests
- Applies routing and HTTP filters
- stat_prefix is required and used for metrics

## Route Configuration

```yaml
route_config:
  name: routes
  virtual_hosts:
    - name: backend
      domains: ["*"]
      routes: [...]
```

### Meaning

- Defines how requests are routed based on URL paths
- `domains: ["*"]` matches all host headers
- `routes` contains individual route definitions

## Route matching

```yaml
- match:
    prefix: "/metadata"
  route:
    cluster: backend
```

### Meaning

- Matches requests with URL path starting with `/metadata`
- Forwards matched requests to the `backend` cluster
- Clusters are defined separately
- Path is forwarded as-is

## Rate Limiting per Route

Rate limiting is applied using the local rate limit HTTP filter

```yaml
typed_per_filter_config:
  envoy.filters.http.local_ratelimit:
    "@type": type.googleapis.com/envoy.extensions.filters.http.local_ratelimit.v3.LocalRateLimit
```

This overrides the global filter configuration only for this route.

## Required Fields for Local Rate Limit

```yaml
stat_prefix: metadata_rl
```

- Required field to identify rate limit statistics
- Must be unique per route

```yaml
filter_enabled:
  default_value:
    numerator: 100
    denominator: HUNDRED
```

- Controls when the rate limit is active
- 100/100 means always enabled

```yaml
filter_enforced:
  default_value:
    numerator: 100
    denominator: HUNDRED
```

- Controls when the rate limit is enforced
- 100/100 means always enforced

## Token Bucket Configuration

```yaml
max_tokens: 10
tokens_per_fill: 5
fill_interval: 1s
```

### Meaning

- Defines the rate limit using a token bucket algorithm
- `max_tokens`: Maximum burst size (e.g., 10 requests)
- `tokens_per_fill`: Number of tokens added per fill interval (e.g., 5 tokens)
- `fill_interval`: Time interval for refilling tokens (e.g., 1 second)

Example:

- 20 tokens every 60s
- Allows 20 requests per minute
- Request 21 receives HTTP 429

## Behavior on Limit Exceeded

```
HTTP/1.1 429 Too Many Requests
```

### Meaning

- No request is forwarded upstream
- No waiting or queuing occurs
- This behavior is intentional and non-configurable

## HTTP Filters

```yaml
http_filters:
  - name: envoy.filters.http.local_ratelimit
  - name: envoy.filters.http.router
```

### Meaning

- **Order matters**: local_ratelimit runs before router
- Rate limiting must occur before routing
- local_ratelimit checks request limits
- router performs the actual upstream request forwarding

## HTTP Router Filter

```yaml
name: envoy.filters.http.router
typed_config:
  "@type": type.googleapis.com/envoy.extensions.filters.http.router.v3.Router
```

### Meaning

- Final filter in the chain
- Performs the actual upstream request forwarding
- Required for any HTTP proxying

## Clusters (Upstreams)

```yaml
clusters:
  - name: backend
    connect_timeout: 5s
    type: logical_dns
```

### Meaning

- A cluster represents an upstream service
- `logical_dns` resolves hostnames via DNS
- Suitable for Docker, Kubernetes, and internal DNS

## Cluster Endpoints

```yaml
load_assignment:
  cluster_name: backend
  endpoints:
    - lb_endpoints:
        - endpoint:
            address:
              socket_address:
                address: backend
                port_value: 5000
```

### Meaning

- Defines where traffic is sent
- `address` can be:
  - Internal container name
  - Internal DNS
  - External domain
- `port_value` is the upstream port

## Cross-Domain Routing

Envoy does not care about domains. Examples that work without modification:

- `service.us.org`
- `service.eu.org`
- `a.b.c.internal.org`

Each upstream is just a cluster with a hostname.

## Failure Modes

**Invalid Configuration**

- Envoy refuses to start
- Error is printed on startup

**Rate Limit Exceeded**

- Request returns 429
- No upstream request is made

**Upstream Down**

- Envoy returns 503

## Validation Guarantees

- Config is validated at startup
- Missing required fields cause startup failure
- No partial or silent misconfiguration

## Operational Notes

- This proxy is stateless
- Safe to scale horizontally
- Rate limits are per-instance (local)
- Global limits require external coordination (not implemented here)

## Summary

This Envoy configuration provides:

- Deterministic request handling
- Hard per-route rate limits
- Minimal latency overhead
- Strong failure isolation for upstream services

---

If you want next (later):

- Extend README with **concurrency limits**
- Add **Retry-After headers**
- Add **global (Redis-backed) rate limits**
- Add **config examples for prod vs dev**
- Generate **OpenAPI-like policy docs** from the Streamlit app

You now have something solid enough to own and maintain confidently.
