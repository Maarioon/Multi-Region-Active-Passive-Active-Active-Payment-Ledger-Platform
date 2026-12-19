# Multi-Region Active-Passive or Active-Active Payment & Ledger Platform

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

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

Full detail, with Windows and macOS/Linux commands, expected output and troubleshooting, is in the [step-by-step guide](docs/STEP-BY-STEP.md). The short version:

1. Install Git and Python 3.11+ (add Docker Desktop and Terraform if the guide's prerequisites list them).
2. Clone and enter the repo: `git clone https://github.com/Maarioon/Multi-Region-Active-Passive-Active-Active-Payment-Ledger-Platform.git` then `cd` into it.
3. Create and activate a virtual environment: `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS/Linux).
4. Install and test:

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

5. Continue with *Build and understand it, step by step* in the guide to run the stack, deploy and adapt it.

## How to prove it works

- `pytest` covers each failover branch and the retry/breaker behaviour.
- `terraform validate`.

## Layout

Every tracked file and what it is for (the step-by-step guide explains each one in depth):

| Path | What it is |
|---|---|
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `requirements-dev.txt` | Python dependencies |
| `resilience/failover.py` | Decide whether promoting the secondary region is safe. |
| `resilience/retry.py` | Retry budget and circuit breaker. |
| `terraform/main.tf` | Terraform configuration (6 resources, 1 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/test_core.py` | Unit tests (3 test functions) |

## License

MIT
