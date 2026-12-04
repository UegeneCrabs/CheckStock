"""Fold stage 18 HTTP traces without logging credentials or response bodies."""

import argparse
import json
import math
from collections import Counter, defaultdict, deque
from pathlib import Path
from statistics import median

MIB = 1 << 20
ROUTE = "/api/unit-economics-1c/ozon"
PRIMARY = {
    "before": ("complete-before", "complete-before-same"),
    "after": ("complete-after", "complete-after-same"),
}
EXTRAS = ("complete-after-identity-only", "complete-before-timer", "complete-after-timer")
PREFLIGHT = ("pg-before", "pg-before-extra", "pg-after-final", "pg-after-extra")
INTERRUPTED = {"warm_mixed", "warm_mutating", "sustained"}
NUMERIC_CACHE = (
    "builds",
    "waiting",
    "active",
    "size",
    "entries",
    "flights",
    "report_bytes",
    "entry_bytes",
    "legacy_bytes",
    "slots_peak",
    "slots_rejected",
    "addressed_peak",
    "addressed_rejected",
    "identity_active",
    "identity_peak",
    "identity_rejected",
    "revision_errors",
    "oversized",
    "invalidated",
    "expired",
    "evicted",
    "errors",
    "rejected",
    "wait_ms",
    "slot_ms",
)


def distribution(values):
    rows = sorted(v for v in values if v is not None)
    if not rows:
        return {"n": 0}
    return {
        "n": len(rows),
        "p50": round(median(rows), 3),
        "p95": round(rows[math.ceil(0.95 * len(rows)) - 1], 3),
        "p99": round(rows[math.ceil(0.99 * len(rows)) - 1], 3),
        "max": round(rows[-1], 3),
    }


def key(row):
    return row.get("method", "GET"), row["url"]


def load_run(root, name):
    with (root / name / "run.json").open(encoding="utf-8") as file:
        data = json.load(file)
    profiles = {e["id"]: e["data"] for e in data["workers"] if e["kind"] == "http_profile"}
    builds = defaultdict(list)
    for event in data["workers"]:
        if event["kind"] == "ozon_list_build":
            builds[event["id"]].append(event["data"])
    runtime = [e["data"] for e in data["workers"] if e["kind"] == "runtime"]
    heartbeat = sorted(item for value in runtime for item in value["heartbeat"])
    samples = sorted(data["memory_samples"])
    for groups in data["cases"].values():
        for group in groups:
            group["run"] = name
            group["event_loop_ms"] = distribution(
                delay for stamp, delay in heartbeat if group["start"] <= stamp <= group["end"]
            )
            group["rss_peak_mib"] = round(
                max((rss for stamp, rss in samples if group["start"] <= stamp <= group["end"]), default=0)
                / MIB,
                3,
            )
            for client in group["clients"]:
                client["profile"] = profiles.get(client["id"], {})
                client["builds"] = builds.get(client["id"], [])
    public_run = {
        "metadata": [e["data"] for e in data["workers"] if e["kind"] == "metadata"],
        "cpu_s": round(sum(e["cpu_s"] for e in runtime), 3),
        "rss_peak_mib": round(max((v for _, v in samples), default=0) / MIB, 3),
        "event_loop_ms": distribution(v for _, v in heartbeat),
        "driver_wall_ms": data["driver_wall_ms"],
        "memory_limit_hit": data["memory_limit_hit"],
        "auth": data["auth"],
        "runtime": [
            {
                **{k: v for k, v in worker.items() if k not in {"heartbeat", "gc"}},
                "gc_pause_ms_by_generation": {
                    str(generation): distribution(
                        duration
                        for _, recorded_generation, duration in worker.get("gc", ())
                        if recorded_generation == generation
                    )
                    for generation in range(3)
                },
            }
            for worker in runtime
        ],
        "builds_outside_requests": dict(Counter(e["namespace"] for e in builds.get(None, ()))),
        "background_builds": [e["data"] for e in data["workers"] if e["kind"] == "background_build"],
    }
    return data["cases"], public_run


def compact_client(row, group_started):
    profile = row["profile"]
    result = {k: v for k, v in row.items() if k not in {"profile", "builds", "id", "started"}}
    result["start_offset_ms"] = round((row["started"] - group_started) * 1000, 3)
    fields = (
        "server_ms",
        "complete",
        "cache",
        "sql_count",
        "sql_ms",
        "driver_ms",
        "json_ms",
        "gzip_ms",
        "http_gzip_ms",
    )
    result.update({k: profile[k] for k in fields if k in profile})
    result["selected_stages_ms"] = {
        k: round(v, 3)
        for k, v in profile.get("stages_ms", {}).items()
        if k.startswith(
            ("revision.", "representation.", "capacity.", "benchmark.pool.", "auth.", "executor.")
        )
    }
    result["cache_metrics"] = {
        k: v for k, v in profile.get("cache_metrics", {}).items() if k in NUMERIC_CACHE
    }
    result["builds"] = [
        {k: v for k, v in e.items() if k in {"namespace", "outcome", "build_ms", "sql", "json_ms", "gzip_ms"}}
        for e in row["builds"]
    ]
    return result


def summarize(groups):
    all_clients = [r for g in groups for r in g["clients"]]
    fast = [r for r in all_clients if r.get("method") == "GET" and r["url"].startswith(ROUTE + "/cabinets/")]
    addressed = [
        r
        for r in all_clients
        if r.get("method") == "GET" and "article=" in r["url"] and "/history?" not in r["url"]
    ]
    cache = defaultdict(Counter)
    weights = defaultdict(list)
    builds = Counter()
    direct = Counter()
    per_phase = []
    for group in groups:
        for report in group.get("publications", ()):
            per_phase.append({"run": group["run"], **report})
    for row in all_clients:
        prof = row["profile"]
        for name, result in prof.get("cache", {}).items():
            cache[name][result] += 1
            if (size := prof.get("cache_metrics", {}).get("entry_bytes")) is not None:
                weights[name].append(size)
        for event in row["builds"]:
            builds[event["namespace"]] += 1
        if not prof.get("cache") and prof.get("stages_ms", {}).get("capacity.work", 0):
            direct[row["url"].split("?")[0]] += 1
    metrics = {}
    for kind in (
        "revision.read",
        "revision.lock",
        "auth.session",
        "representation.json",
        "executor.wait",
        "capacity.queue",
        "capacity.work",
        "representation.inflate",
    ):
        metrics[kind] = distribution(r["profile"].get("stages_ms", {}).get(kind) for r in all_clients)
    for kind in ("sql_count", "sql_ms", "driver_ms", "json_ms", "gzip_ms", "http_gzip_ms"):
        metrics[kind] = distribution(r["profile"].get(kind) for r in all_clients)
    peaks = {
        kind: max((r["profile"].get("cache_metrics", {}).get(kind, 0) for r in all_clients), default=0)
        for kind in NUMERIC_CACHE
    }
    for kind in ("entry_bytes", "report_bytes", "legacy_bytes"):
        metrics[kind] = distribution(r["profile"].get("cache_metrics", {}).get(kind) for r in all_clients)
    return {
        "groups": len(groups),
        "requests": len(all_clients),
        "statuses": dict(Counter(r["status"] for r in all_clients)),
        "transport_errors": dict(Counter(r["error"] for r in all_clients if r.get("error"))),
        "aborted": sum(bool(r.get("client_aborted")) for r in all_clients),
        "retry_after": dict(Counter(r["retry_after"] for r in all_clients if r.get("retry_after"))),
        "profiles": sum(bool(r["profile"]) for r in all_clients),
        "client_ms": distribution(r["ms"] for r in all_clients),
        "ttfb_ms": distribution(r.get("first_body_ms") for r in all_clients),
        "headers_ms": distribution(r.get("headers_ms") for r in all_clients),
        "last_byte_ms": distribution(r.get("body_last_ms") for r in all_clients),
        "group_ms": distribution(g["ms"] for g in groups),
        "fast_get_ms": distribution(r["ms"] for r in fast),
        "fast_schedule_ms": distribution(r.get("schedule_ms") for r in fast),
        "addressed_ms": distribution(r["ms"] for r in addressed),
        "cache_states": {k: dict(v) for k, v in cache.items()},
        "entry_bytes_by_namespace": {k: distribution(v) for k, v in weights.items()},
        "request_builds": dict(builds),
        "direct_capacity_operations": dict(direct),
        "request_metrics": metrics,
        "max_profile_counters": peaks,
        "publications": per_phase,
        "details": [
            {
                "run": group["run"],
                "group_ms": round(group["ms"], 3),
                "rss_peak_mib": group["rss_peak_mib"],
                "event_loop_ms": group["event_loop_ms"],
                "clients": [compact_client(r, group["start"]) for r in group["clients"]],
            }
            for group in groups
        ],
    }


def compare(before, after):
    results = {}
    for name in sorted(before.keys() & after.keys() - INTERRUPTED):
        checked, differences = 0, []
        for prior, current in zip(before[name], after[name], strict=False):
            tracked = defaultdict(deque)
            for row in prior["clients"]:
                if row.get("sha256"):
                    tracked[key(row)].append(row)
            for row in current["clients"]:
                if row.get("sha256") and (candidates := tracked[key(row)]):
                    prev = candidates.popleft()
                    checked += 1
                    if prev["sha256"] != row["sha256"]:
                        differences.append(
                            {
                                "url": row["url"],
                                "before_sha256": prev["sha256"],
                                "after_sha256": row["sha256"],
                                "before_wire_bytes": prev.get("raw_bytes"),
                                "after_wire_bytes": row.get("raw_bytes"),
                            }
                        )
        results[name] = {"checked": checked, "differences": differences}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    facts, private = {}, {}
    for name in (*PRIMARY["before"], *PRIMARY["after"], *EXTRAS, *PREFLIGHT):
        if (args.runs / name / "run.json").is_file():
            private[name], facts[name] = load_run(args.runs, name)
    sides = {"before": defaultdict(list), "after": defaultdict(list)}
    for side, labels in PRIMARY.items():
        for label in labels:
            for name, groups in private.get(label, {}).items():
                sides[side][name].extend(groups)
    finance = {
        file.stem.removeprefix("financial-"): json.loads(file.read_bytes())
        for file in sorted(args.runs.parent.glob("financial-*.json"))
    }
    verification_root = args.runs.parent
    probe = verification_root / "revision-probe-result.json"
    promotion_weights = verification_root / "promotions-weight.json"
    output = {
        "case_units": {"latencies": "ms", "byte_counts": "B", "memory": "MiB"},
        "basis": PRIMARY,
        "fixture": {
            "ozon_products": 816,
            "stores": 7,
            "order_lines": 116044,
            "financial_snapshots": 12312,
            "journal_rows": 2904,
            "advertising_windows": 562,
            "advertising_sidecar_rows": 219,
            "business_date_moscow": "2026-11-27",
            "rss_limit_mib": 1850,
        },
        "runs": facts,
        "http": {side: {k: summarize(v) for k, v in cases.items()} for side, cases in sides.items()},
        "supplemental": {
            name: {k: summarize(v) for k, v in private[name].items()} for name in EXTRAS if name in private
        },
        "body_sha256_pairs": compare(sides["before"], sides["after"]),
        "financial": finance,
        "revision_probe": json.loads(probe.read_bytes()) if probe.is_file() else None,
        "synthetic_promotion_weights": json.loads(promotion_weights.read_bytes())
        if promotion_weights.is_file()
        else None,
        "preliminary_incomplete_fixture": {
            name: {
                k: {n: v for n, v in summarize(groups).items() if n != "details"}
                for k, groups in private[name].items()
            }
            for name in PREFLIGHT
            if name in private
        },
    }
    args.output.write_text(
        json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
