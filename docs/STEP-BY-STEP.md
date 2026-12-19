# Multi-Region Active-Passive or Active-Active Payment & Ledger Platform: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

Resilience controls for a payment ledger: replication-lag-aware failover decisions, retry budgets and circuit breakers, and Aurora/DynamoDB global infrastructure.

**The problem it solves.** Payment systems cannot lose ledger entries during regional brownouts or deploy regressions. The hard parts are the RPO/latency trade-off, split-brain on failover, and retries that turn a slowdown into an outage.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2 |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** The unit tests pass (3 tests on the last run). `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/Multi-Region-Active-Passive-Active-Active-Payment-Ledger-Platform.git
cd Multi-Region-Active-Passive-Active-Active-Payment-Ledger-Platform
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `requirements-dev.txt` | Python dependencies |
| `resilience/__init__.py` | Package marker |
| `resilience/failover.py` | Decide whether promoting the secondary region is safe. |
| `resilience/retry.py` | Retry budget and circuit breaker. |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/main.tf` | Terraform configuration (6 resources, 1 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/__init__.py` | Package marker |
| `tests/test_core.py` | Unit tests (3 test functions) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install -r requirements-dev.txt
```
`requirements-dev.txt` lists exactly what is needed:

```text
pytest>=8
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
3 passed, 1 warning in 0.04s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. Route 53 failover routing with health checks in front of regional ALBs and container...

**What and why.** Route 53 failover routing with health checks in front of regional ALBs and container clusters; Aurora Global Database or DynamoDB Global Tables hold the ledger.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_rds_global_cluster` | `ledger` | Aurora Global Database |
| `aws_dynamodb_table` | `idempotency` | DynamoDB table |
| `aws_route53_zone` | `z` | DNS zone |
| `aws_route53_health_check` | `primary` | Route 53 health check used for failover |
| `aws_route53_record` | `primary` | DNS record |
| `aws_route53_record` | `secondary` | DNS record |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 1.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 2. A failover advisor decides whether promotion is safe: it checks replica lag against...

**What and why.** A failover advisor decides whether promotion is safe: it checks replica lag against the RPO, requires a quorum of failed health signals, and refuses if the primary might still be writing.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 3. Clients use a retry budget and circuit breaker so retries cannot exceed a fixed...

**What and why.** Clients use a retry budget and circuit breaker so retries cannot exceed a fixed fraction of traffic.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 4. Supporting files that wire the pieces together

**What and why.** Supporting files that wire the pieces together

**Files for this step:** `resilience/failover.py`, `resilience/retry.py`

`resilience/failover.py` explained: Decide whether promoting the secondary region is safe.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `Evidence` | class | `` | see source |
| `decide` | def | `(e: Evidence, rpo_s: float=1.0, accept_data_loss: bool=False) -> tuple[str, str]` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `decide` (line 15)
  - **Takes** `e` (`Evidence`), `rpo_s` (`float`), `accept_data_loss` (`bool`)
  - **Decides on** `e.health_checks_total == 0 or e.health_checks_failed * 2 <= e.health_checks_tota`; `not e.primary_fenced`; `e.lag_s > rpo_s and (not accept_data_loss)`; `e.lag_s <= rpo_s`
  - **Returns** `('promote', 'approved data loss')`; `('stay', 'primary still healthy by majority of checkers')`; `('fence-first', 'primary may still accept writes; fence it before prom`

<details>
<summary><code>resilience/failover.py</code> (24 lines) &mdash; click to read the full file</summary>

```python
"""Decide whether promoting the secondary region is safe."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Evidence:
    lag_s: float
    health_checks_failed: int
    health_checks_total: int
    primary_fenced: bool


def decide(e: Evidence, rpo_s: float = 1.0, accept_data_loss: bool = False) -> tuple[str, str]:
    if e.health_checks_total == 0 or e.health_checks_failed * 2 <= e.health_checks_total:
        return "stay", "primary still healthy by majority of checkers"
    if not e.primary_fenced:
        return "fence-first", "primary may still accept writes; fence it before promotion (split-brain risk)"
    if e.lag_s > rpo_s and not accept_data_loss:
        return "needs-approval", f"replica lag {e.lag_s}s exceeds RPO {rpo_s}s; promotion would lose data"
    if e.lag_s <= rpo_s:
        return "promote", "quorum failed, primary fenced, lag within RPO"
    return "promote", "approved data loss"
```

</details>

`resilience/retry.py` explained: Retry budget and circuit breaker.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `RetryBudget` | class | `` | Allow retries only while retries <= ratio * requests (plus a small floor). Methods: `on_request`, `allow_retry` |
| `CircuitBreaker` | class | `` | Methods: `allow`, `record` |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `RetryBudget.__init__` (line 8)
  - **Takes** `ratio` (`float`), `floor` (`int`)
- `RetryBudget.on_request` (line 11)
  - **Updates state** `self.requests`
- `RetryBudget.allow_retry` (line 14)
  - **Decides on** `self.retries < self.floor + self.ratio * self.requests`
  - **Updates state** `self.retries`
  - **Returns** `False`; `True`
- `CircuitBreaker.__init__` (line 22)
  - **Takes** `failures` (`int`), `cooldown_s` (`float`)
- `CircuitBreaker.allow` (line 25)
  - **Takes** `now` (`float`)
  - **Decides on** `self.opened_at is None`; `now - self.opened_at >= self.cooldown`
  - **Returns** `False`; `True`
- `CircuitBreaker.record` (line 32)
  - **Takes** `ok` (`bool`), `now` (`float`)
  - **Decides on** `ok`; `self.count >= self.failures`
  - **Updates state** `self.count`, `self.opened_at`

<details>
<summary><code>resilience/retry.py</code> (38 lines) &mdash; click to read the full file</summary>

```python
"""Retry budget and circuit breaker."""
from __future__ import annotations


class RetryBudget:
    """Allow retries only while retries <= ratio * requests (plus a small floor)."""

    def __init__(self, ratio: float = 0.1, floor: int = 10):
        self.ratio, self.floor, self.requests, self.retries = ratio, floor, 0, 0

    def on_request(self) -> None:
        self.requests += 1

    def allow_retry(self) -> bool:
        if self.retries < self.floor + self.ratio * self.requests:
            self.retries += 1
            return True
        return False


class CircuitBreaker:
    def __init__(self, failures: int = 5, cooldown_s: float = 30):
        self.failures, self.cooldown, self.count, self.opened_at = failures, cooldown_s, 0, None

    def allow(self, now: float) -> bool:
        if self.opened_at is None:
            return True
        if now - self.opened_at >= self.cooldown:
            return True                      # half-open: let one probe through
        return False

    def record(self, ok: bool, now: float) -> None:
        if ok:
            self.count, self.opened_at = 0, None
        else:
            self.count += 1
            if self.count >= self.failures:
                self.opened_at = now
```

</details>

**Checkpoint 4.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `main.tf`, `versions.tf`. Providers: aws.

**Variables you can set**

| Variable | Type | Default | Meaning |
|---|---|---|---|
| `domain` | `string` | `"ledger.example.com"` | see the file |

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_rds_global_cluster` | `ledger` | Aurora Global Database |
| `aws_dynamodb_table` | `idempotency` | DynamoDB table |
| `aws_route53_zone` | `z` | DNS zone |
| `aws_route53_health_check` | `primary` | Route 53 health check used for failover |
| `aws_route53_record` | `primary` | DNS record |
| `aws_route53_record` | `secondary` | DNS record |

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
domain = "ledger.example.com"
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/main.tf</code> (69 lines) &mdash; click to read the full file</summary>

```hcl
provider "aws" {
  region = "us-east-1"
}

variable "domain" {
  type    = string
  default = "ledger.example.com"
}

resource "aws_rds_global_cluster" "ledger" {
  global_cluster_identifier = "ledger"
  engine                    = "aurora-postgresql"
  engine_version            = "15.4"
  database_name             = "ledger"
  storage_encrypted         = true
}

resource "aws_dynamodb_table" "idempotency" {
  name             = "ledger-idempotency"
  billing_mode     = "PAY_PER_REQUEST"
  hash_key         = "pk"
  stream_enabled   = true
  stream_view_type = "NEW_AND_OLD_IMAGES"
  attribute {
    name = "pk"
    type = "S"
  }
  replica {
    region_name = "us-west-2"
  }
}

resource "aws_route53_zone" "z" {
  name = var.domain
}

resource "aws_route53_health_check" "primary" {
  fqdn              = "primary.${var.domain}"
  port              = 443
  type              = "HTTPS"
  resource_path     = "/health"
  failure_threshold = 3
  request_interval  = 10
}

resource "aws_route53_record" "primary" {
  zone_id         = aws_route53_zone.z.zone_id
  name            = "api.${var.domain}"
  type            = "CNAME"
  ttl             = 30
  records         = ["primary.${var.domain}"]
  set_identifier  = "primary"
  health_check_id = aws_route53_health_check.primary.id
  failover_routing_policy {
    type = "PRIMARY"
  }
}

resource "aws_route53_record" "secondary" {
  zone_id        = aws_route53_zone.z.zone_id
  name           = "api.${var.domain}"
  type           = "CNAME"
  ttl            = 30
  records        = ["secondary.${var.domain}"]
  set_identifier = "secondary"
  failover_routing_policy {
    type = "SECONDARY"
  }
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (9 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_core.py` | `test_failover_branches` | Failover branches. |
| `tests/test_core.py` | `test_retry_budget_caps_amplification` | Retry budget caps amplification. |
| `tests/test_core.py` | `test_breaker_opens_and_recovers` | Breaker opens and recovers. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

**Further checks suggested by the project:**

- `pytest` covers each failover branch and the retry/breaker behaviour.
- `terraform validate`.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (28 lines) &mdash; click to read the full file</summary>

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python -m pytest -q

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: 1.9.8 }
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false -input=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

### Design decisions you should understand before changing anything

| Challenge | Approach |
|---|---|
| Replication lag vs RPO | Promotion is blocked (or needs explicit data-loss approval) when lag exceeds RPO |
| Split-brain | Fencing flag must confirm the old primary is read-only before promotion |
| Cascading retries | Retry budget caps retries at a fraction of requests; breaker opens on repeated failure |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

