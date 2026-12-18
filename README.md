# Multi-Region Active-Passive or Active-Active Payment & Ledger Platform

Resilience controls for a payment ledger: replication-lag-aware failover decisions, retry budgets and circuit breakers, and Aurora/DynamoDB global infrastructure.

![Architecture](docs/architecture.svg)

## Problem

Payment systems cannot lose ledger entries during regional brownouts or deploy regressions. The hard parts are the RPO/latency trade-off, split-brain on failover, and retries that turn a slowdown into an outage.

## Architecture

- Route 53 failover routing with health checks in front of regional ALBs and container clusters; Aurora Global Database or DynamoDB Global Tables hold the ledger.
- A failover advisor decides whether promotion is safe: it checks replica lag against the RPO, requires a quorum of failed health signals, and refuses if the primary might still be writing.
- Clients use a retry budget and circuit breaker so retries cannot exceed a fixed fraction of traffic.

| Component | Role |
|---|---|
| `resilience/failover.py` | Promotion decision from lag, health quorum and fencing status |
| `resilience/retry.py` | Retry budget (token bucket) and circuit breaker |
| `terraform/` | Aurora global cluster, DynamoDB global table, failover DNS and health check |

## Operational challenges and how this design handles them

| Challenge | Approach |
|---|---|
| Replication lag vs RPO | Promotion is blocked (or needs explicit data-loss approval) when lag exceeds RPO |
| Split-brain | Fencing flag must confirm the old primary is read-only before promotion |
| Cascading retries | Retry budget caps retries at a fraction of requests; breaker opens on repeated failure |

## Getting started

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

## How to prove it works

- `pytest` covers each failover branch and the retry/breaker behaviour.
- `terraform validate`.

## Layout

```
src dirs   resilience
terraform/  infrastructure
tests/      unit tests
```

## License

MIT
