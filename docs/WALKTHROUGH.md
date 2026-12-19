# Hands-on walkthrough: deciding when it is safe to fail over a payment database

"Just switch to the backup region" is the most dangerous sentence in disaster recovery. If the old primary is still alive and accepting writes when you promote the replica, you now have **two writers** (a **split brain**), and reconciling diverged payment data is a nightmare. If you promote while the replica is seconds behind, you **lose committed payments**. This project encodes the decision as a small, testable function (`decide`), adds the resilience patterns that keep a struggling service from collapsing (**retry budget**, **circuit breaker**), and provides the multi-region AWS data layer.

Time: about 75 minutes. Python 3.11+ locally. Terraform 1.6+ and a lab AWS account for the cloud part (Aurora global databases are expensive; plan only, or destroy right after).

---

## Step 1. Tests

```powershell
git clone https://github.com/Maarioon/Multi-Region-Active-Passive-Active-Active-Payment-Ledger-Platform.git
cd Multi-Region-Active-Passive-Active-Active-Payment-Ledger-Platform
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```

## Step 2. The failover decision (`resilience/failover.py`)

Input is an `Evidence` record: replica lag in seconds, how many health checkers failed out of how many, and whether the old primary has been **fenced** (cut off from accepting writes). `decide(evidence, rpo_s=1.0, accept_data_loss=False)` returns `(action, reason)`, checking in this order:

1. **Majority rule:** if half or fewer of the checkers report failure, `stay`. One broken checker (or one network path) must not cause a failover.
2. **Fencing:** if the primary is failing but not fenced, `fence-first`. You must stop the old primary from writing *before* you promote anything.
3. **RPO:** if replica lag exceeds the RPO and nobody accepted data loss, `needs-approval`. A human must choose between waiting and losing data.
4. Otherwise `promote`.

Real outputs for six situations:

| Evidence | Decision |
|---|---|
| lag 0.2 s, 1 of 5 checkers failing, not fenced | `stay`: primary still healthy by majority |
| lag 0.2 s, 4 of 5 failing, **not fenced** | `fence-first`: split-brain risk |
| lag 0.2 s, 4 of 5 failing, fenced | `promote`: quorum failed, fenced, lag within RPO |
| lag 3.0 s, 4 of 5 failing, fenced | `needs-approval`: lag 3.0 s exceeds RPO 1.0 s |
| same, with `accept_data_loss=True` | `promote`: approved data loss |
| no checks at all (0 of 0) | `stay`: no evidence is not evidence of failure |

Notice that the dangerous action (promote) needs **three** conditions at once. Automation may do the safe parts (fencing, paging) while a person decides the irreversible one.

## Step 3. Retry budget (`resilience/retry.py`)

Retries make a struggling service worse: if every client retries every failure, load multiplies. `RetryBudget(ratio=0.1, floor=10)` allows a retry only while total retries stay under `floor + ratio x requests`:

```text
after 100 requests: 50 retry attempts -> 20 allowed   (10 floor + 10 % of 100)
with 0 requests:    50 retry attempts -> 10 allowed   (just the floor)
```

So retries can never exceed about 10 % extra load, however bad the failure. Spread retries with jittered exponential backoff on top.

## Step 4. Circuit breaker (`CircuitBreaker`)

After `failures` consecutive failures (default 5; 3 in the example) the breaker **opens**, and `allow(now)` returns `False` until `cooldown_s` has passed; then it lets calls through again (**half-open**), and one success closes it (`record(True, now)` resets the count). Real run with threshold 3, cooldown 30 s, failures at t=0,1,2:

```text
allow(5)  -> False     (open, only 3 s elapsed)
allow(31) -> False     (29 s elapsed)
allow(32) -> True      (30 s elapsed: half-open)
record(True, 32); allow(33) -> True, failure count 0   (closed again)
```

Honest note: the code comment says half-open lets "one probe" through, but the implementation lets **every** call through once the cooldown has passed, until a failure re-opens it. A stricter breaker would admit a single probe (exercise 1).

## Step 5. The infrastructure (`terraform/main.tf`)

- `aws_rds_global_cluster.ledger`: Aurora PostgreSQL 15.4 **global database**, storage encrypted, with typically sub-second cross-region replication. (You must add the regional clusters and instances as members; this file creates the global cluster definition.)
- `aws_dynamodb_table.ledger-idempotency`: idempotency keys with streams and a **replica in `us-west-2`**, so a retried payment is recognised in either region.
- Route 53: a hosted zone for `var.domain`, an HTTPS health check on `primary.<domain>/health` (every 10 s, 3 failures), and **failover** CNAME records for `api.<domain>` (PRIMARY with the health check, SECONDARY to `secondary.<domain>`), TTL 30 s.

The domain default `ledger.example.com` is a placeholder; supply a real domain, and create the `primary.` and `secondary.` records that point at your load balancers.

```powershell
aws sso login
cd terraform
terraform init
terraform validate
terraform plan -out tfplan
```

Route 53 failover switches DNS **automatically** when the health check fails, which on its own would bypass the careful `decide` logic. For a payment ledger, treat DNS failover as the *traffic* switch that happens only after the *database* promotion decision, or keep the secondary record pointing at a read-only mode until promotion is approved.

## Exercises

1. Make the breaker half-open admit exactly one probe (a `probing` flag).
2. Add a `min_checkers` condition to `decide` so 1 of 2 checkers cannot trigger anything.
3. Write the executable runbook: a script that, given `promote`, calls `aws rds failover-global-cluster` and records the time for RTO.
4. Add a jittered exponential backoff helper and test its bounds.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Global cluster plan fails on engine version | Version not available in region | Pick a supported Aurora PostgreSQL version |
| Health check stays unhealthy | Placeholder domain | Use real, reachable endpoints |
| Failover happened with data missing | DNS switched before checking lag | Gate the switch on `decide` |

## Clean up

`terraform destroy` (global clusters bill continuously).
