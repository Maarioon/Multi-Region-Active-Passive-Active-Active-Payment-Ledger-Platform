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
