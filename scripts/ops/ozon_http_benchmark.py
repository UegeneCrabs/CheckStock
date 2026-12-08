import argparse
import concurrent.futures
import json
import os
import subprocess
import time
from contextlib import nullcontext
from datetime import date, timedelta
from pathlib import Path
from typing import TextIO
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

type Sample = dict[str, str | int | float]

BASE = "/api/unit-economics-1c/ozon"


def run_benchmark(
    origin: str, cookie: str, store: str, article: str, end: date, repeats: int
) -> list[Sample]:
    url = urlsplit(origin)
    if (
        url.scheme != "http"
        or url.hostname not in {"127.0.0.1", "::1", "localhost"}
        or url.username
        or url.password
        or url.path.strip("/")
        or url.query
        or url.fragment
    ):
        raise ValueError("Use a local HTTP origin (optionally an SSH tunnel to a test instance)")
    if any(ord(c) < 33 or c in '"\\;' for c in cookie) or not cookie:
        raise ValueError("Invalid benchmark session")
    item = urlencode({"store": store, "article": article})
    routes = {
        "list": BASE,
        "custom": BASE + "?" + urlencode({"date_from": end - timedelta(days=6), "date_to": end}),
        "store": BASE + "?" + urlencode({"store": store}),
        "detail": BASE + "?" + item,
        "warehouses": BASE + "/warehouses?" + item,
        "history": BASE + "/history?" + item + "&days=14",
        "cabinet": BASE + "/cabinets/" + store,
        "chart_settings": BASE + "/history/settings",
        "target": BASE + "/reports/target-price?" + item,
    }

    def measure(case: str, route: str, encoding: str) -> Sample:
        rid = uuid4().hex
        output = "%{http_code} %{time_starttransfer} %{time_total} %{size_download} %{size_header}"
        result = subprocess.run(
            [
                "curl",
                "--disable",
                "--silent",
                "--show-error",
                "--noproxy",
                "*",
                "--max-time",
                "180",
                "--config",
                "-",
                "-H",
                "Accept: application/json",
                "-H",
                "Accept-Encoding: " + encoding,
                "-H",
                "X-Request-ID: " + rid,
                "-o",
                os.devnull,
                "-w",
                output,
                origin.rstrip("/") + routes[route],
            ],
            input='header = "Cookie: paketa_session=' + cookie + '"\n',
            text=True,
            capture_output=True,
            check=True,
        )
        status, first, total, body, headers = result.stdout.split()
        if status != "200":
            raise RuntimeError(f"{case}/{route} HTTP {status}, request_id={rid}")
        return {
            "case": case,
            "route": route,
            "id": rid,
            "requested_encoding": encoding,
            "ttfb_ms": float(first) * 1000,
            "transfer_ms": (float(total) - float(first)) * 1000,
            "total_ms": float(total) * 1000,
            "body_bytes": int(body),
            "http_bytes": int(body) + int(headers),
        }

    rows = [measure("first", "list", "gzip")]
    for _ in range(repeats):
        for route, encoding in (
            ("list", "gzip"),
            ("list", "identity"),
            ("custom", "gzip"),
            ("custom", "identity"),
            ("store", "gzip"),
            ("detail", "gzip"),
            ("warehouses", "gzip"),
            ("history", "gzip"),
        ):
            rows.append(measure(route + "-" + encoding, route, encoding))
        blocks = ("detail", "history", "warehouses", "cabinet", "chart_settings", "target")
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(blocks)) as pool:
            start = time.perf_counter()
            batch = list(pool.map(lambda route: measure("blocks", route, "gzip"), blocks))
            elapsed = (time.perf_counter() - start) * 1000
        for row in batch:
            row["batch_ms"] = elapsed
        rows.extend(batch)
    return rows


def read_profiles(stream: TextIO, ids: set[str]) -> dict[str, object]:
    result: dict[str, object] = {}
    deadline = time.monotonic() + 5
    while ids.difference(result):
        line = stream.readline()
        if line:
            if " | http_profile {" in line:
                payload, _, rid = line.rstrip().rpartition(" request_id=")
                if rid in ids:
                    result[rid] = json.loads(payload.split(" | http_profile ", 1)[1])
        elif time.monotonic() >= deadline:
            raise RuntimeError(
                f"Missing HTTP profiles: {len(ids.difference(result))}. Check the worker log and recording switch."
            )
        else:
            time.sleep(0.05)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", required=True)
    parser.add_argument("--store", required=True)
    parser.add_argument("--article", required=True)
    parser.add_argument("--period-end", type=date.fromisoformat, required=True)
    parser.add_argument("--repeats", type=int, default=3, choices=range(1, 31))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile-log", type=Path, help="Local application log of the profiled worker")
    args = parser.parse_args()
    with args.profile_log.open(encoding="utf-8") if args.profile_log else nullcontext() as log:
        if log is not None:
            log.seek(0, 2)
        rows = run_benchmark(
            args.origin,
            os.environ["OZON_BENCH_SESSION"],
            args.store,
            args.article,
            args.period_end,
            args.repeats,
        )
        profiles = read_profiles(log, {str(row["id"]) for row in rows}) if log is not None else {}
    args.output.write_text(json.dumps({"samples": rows, "profiles": profiles}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
