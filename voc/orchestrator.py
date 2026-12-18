"""Graph-shaped state machine.

Stages are nodes; their declared dependencies are edges. The runner executes
any node whose dependencies are satisfied, in topological order. This is NOT a
hard-coded line — stages 2 and 5 both depend only on stage 1, so they form the
two parallel branches from the design. Building it graph-shaped from day one
makes the later LangGraph port a mechanical node-for-node swap.

A "stage" is any module exposing this protocol:
    STAGE: str                      # unique node name, e.g. "s0_ingest"
    DEPS: list[str]                 # names of stages that must run first
    NEEDS_MODEL: str | None         # which model must be resident (I6); None = none
    def input_hash(conn) -> str     # fingerprint of this stage's input (I5)
    def run(conn) -> dict           # do the work, write rows, return stats
"""
from __future__ import annotations

import os
import time
import uuid
from typing import Protocol

from . import config, db, domains, models
from .stages import (s0_ingest, s1_clean, s2_extract, s3_themes, s4_evidence, s5_signals,
                     s6_recommend, s7_critic)


class Stage(Protocol):
    STAGE: str
    DEPS: list[str]
    NEEDS_MODEL: str | None

    def input_hash(self, conn) -> str: ...
    def run(self, conn) -> dict: ...


# Register stages here. Order does not matter — DEPS define execution order.
# Later stages (s5_churn ... s7_critic) slot in as their modules land.
REGISTRY: list[Stage] = [s0_ingest, s1_clean, s2_extract, s3_themes, s4_evidence,
                          s5_signals, s6_recommend, s7_critic]  # type: ignore[list-item]

# A stage whose per-item failure rate is above this is logged 'partial', not
# 'ok': its output still flows downstream, but it is NOT cached, so the next
# run re-runs it and retries only the failed items (successes are checkpointed).
MAX_FAIL_RATE = float(os.environ.get("VOC_MAX_FAIL_RATE", "0.05"))


def _failure_rate(stats: dict) -> tuple[int, int]:
    """(failed, attempted) from a stage's stats; (0, 0) if it doesn't report them."""
    failed = int(stats.get("failed", 0) or 0)
    attempted = int(stats.get("attempted", stats.get("items", 0)) or 0)
    return failed, attempted


# --- Graph building ---------------------------------------------------------
def _topo_order(stages: list[Stage]) -> list[Stage]:
    """Kahn's algorithm. Raises on a missing dep or a cycle."""
    by_name = {s.STAGE: s for s in stages}
    for s in stages:
        for d in s.DEPS:
            if d not in by_name:
                raise ValueError(f"stage '{s.STAGE}' depends on unknown stage '{d}'")

    indeg = {s.STAGE: len(s.DEPS) for s in stages}
    ready = sorted([n for n, d in indeg.items() if d == 0])
    order: list[str] = []
    while ready:
        n = ready.pop(0)
        order.append(n)
        for s in stages:  # decrement dependents of n
            if n in s.DEPS:
                indeg[s.STAGE] -= 1
                if indeg[s.STAGE] == 0:
                    ready.append(s.STAGE)
        ready.sort()
    if len(order) != len(stages):
        raise ValueError("dependency cycle detected among stages")
    return [by_name[n] for n in order]


def _ancestors(target: str, by_name: dict[str, Stage]) -> set[str]:
    """All stages that must run before `target` (plus target itself)."""
    seen: set[str] = set()
    stack = [target]
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        stack.extend(by_name[n].DEPS)
    return seen


# --- Runner -----------------------------------------------------------------
def run_pipeline(conn, *, target: str | None = None, run_id: str | None = None,
                 retry_failed: bool = False) -> None:
    """Run the graph up to and including `target` (default: everything).

    retry_failed: stages with open dead letters are made stale first, so they
    re-run and retry just the items that failed."""
    run_id = run_id or uuid.uuid4().hex[:12]
    by_name = {s.STAGE: s for s in REGISTRY}

    if retry_failed:
        open_dl = db.open_dead_letters(conn)
        for name, n in sorted(open_dl.items()):
            if name in by_name:
                print(f"[{name}] retrying {n} failed item(s)")
                db.invalidate(conn, name)
        if not open_dl:
            print("no failed items to retry")
        conn.commit()

    stages = REGISTRY
    if target is not None:
        if target not in by_name:
            raise ValueError(f"unknown target stage '{target}'")
        keep = _ancestors(target, by_name)
        stages = [s for s in REGISTRY if s.STAGE in keep]

    print(f"=== run {run_id} ===")
    for stage in _topo_order(stages):
        name = stage.STAGE
        ihash = stage.input_hash(conn)

        if db.cache_hit(conn, name, ihash, deps=stage.DEPS):
            print(f"[{name}] cache hit ({ihash[:10]}) - skipped")
            db.log_run(conn, run_id=run_id, stage=name, input_hash=ihash,
                       status="skipped_cache")
            continue

        models.ensure(stage.NEEDS_MODEL)
        db.resolve_dead_letters(conn, name)  # this run retries them; re-failures re-open
        t0 = time.perf_counter()
        try:
            stats = stage.run(conn)
            dt = int((time.perf_counter() - t0) * 1000)
            failed, attempted = _failure_rate(stats)
            partial = attempted > 0 and failed / attempted > MAX_FAIL_RATE
            status = "partial" if partial else "ok"
            db.log_run(conn, run_id=run_id, stage=name, input_hash=ihash,
                       status=status, model=stage.NEEDS_MODEL, latency_ms=dt,
                       error=(f"{failed}/{attempted} items failed" if failed else None))
            summary = ", ".join(f"{k}={v}" for k, v in stats.items())
            print(f"[{name}] {status} in {dt} ms - {summary}")
            if partial:
                print(f"[{name}] WARNING {failed}/{attempted} failed "
                      f"(> {MAX_FAIL_RATE:.0%}): not cached; the next run retries them")
            elif failed:
                print(f"[{name}] note: {failed} item(s) dead-lettered; "
                      f"retry with --retry-failed")
        except Exception as exc:  # stage-level failure: log and halt
            dt = int((time.perf_counter() - t0) * 1000)
            db.log_run(conn, run_id=run_id, stage=name, input_hash=ihash,
                       status="failed", model=stage.NEEDS_MODEL, latency_ms=dt,
                       error=f"{type(exc).__name__}: {exc}")
            print(f"[{name}] FAILED in {dt} ms - {type(exc).__name__}: {exc}")
            raise


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Run the VoC pipeline.")
    ap.add_argument("--domain", help="domain pack in voc/domains/ (default: card_disputes)")
    ap.add_argument("--target", help="run up to this stage only (e.g. s1_clean)")
    ap.add_argument("--db", help="override DB path")
    ap.add_argument("--retry-failed", action="store_true",
                    help="re-run stages that have dead-lettered items, retrying only those items")
    args = ap.parse_args(argv)

    if args.domain:
        os.environ["VOC_DOMAIN"] = args.domain
    domains.active()  # fail fast on an unknown pack
    conn = db.connect(args.db)
    print(f"domain: {config.domain_name()}  db: {args.db or config.db_path()}")
    db.init_db(conn)
    try:
        run_pipeline(conn, target=args.target, retry_failed=args.retry_failed)
    finally:
        models.release()  # free the last resident model's memory (I6)
        conn.close()


if __name__ == "__main__":
    main()
