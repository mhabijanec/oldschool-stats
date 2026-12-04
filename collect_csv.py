#!/usr/bin/env python3
"""Fetch status and queue metrics and append to CSV files."""

import csv
import json
import os
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen

BASE_URL = "https://oldschool.to"
STATUS_PATH = "/api/server/status"
QUEUES_PATH = "/api/server/queues"

SAMPLES_CSV = "samples.csv"
QUEUES_CSV = "queues.csv"

SAMPLES_HEADER = [
    "collected_at",
    "epoch",
    "online_count",
    "online_updated_at",
    "bg_total",
    "dungeon_total",
    "queues_available",
    "queues_last_updated",
    "links_ok",
    "notes",
]

QUEUES_HEADER = [
    "collected_at",
    "epoch",
    "queue_type",
    "name",
    "queued",
    "tank",
    "healer",
    "dps",
    "unknown",
]


def to_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return ""


def fetch_json(path, timeout=10.0, attempts=2):
    url = BASE_URL + path
    last_error = None
    for attempt in range(attempts):
        try:
            req = Request(
                url,
                headers={
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                    "User-Agent": "OSTO-Activity-Collector/1.0",
                },
            )
            with urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"expected JSON object, got {type(data).__name__}")
            return data
        except Exception as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
    raise last_error


def append_rows(filepath, header, rows):
    if not rows:
        return
    file_exists = os.path.exists(filepath) and os.path.getsize(filepath) > 0
    with open(filepath, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(header)
        writer.writerows(rows)


def main():
    now = datetime.now(timezone.utc)
    collected_at = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    epoch = int(now.timestamp())

    notes = []
    links_ok = 1
    online_count = ""
    online_updated_at = ""
    bg_total = ""
    dungeon_total = ""
    queues_available = ""
    queues_last_updated = ""
    queue_rows = []

    try:
        status = fetch_json(STATUS_PATH)
        server_status = status.get("server_status") or {}
        online_count = to_int(server_status.get("online_count"))
        online_updated_at = server_status.get("updated_at") or ""
    except Exception as exc:
        links_ok = 0
        notes.append(f"status failed: {exc}")

    try:
        queues = fetch_json(QUEUES_PATH)
        available = queues.get("available")
        queues_available = 1 if available is not False else 0
        payload = queues.get("data") or {}
        queues_last_updated = payload.get("lastUpdated") or queues.get("timestamp") or ""

        totals = payload.get("playersTotals") or {}
        bg_total = to_int(totals.get("bgs"))
        dungeon_total = to_int(totals.get("dungeons"))

        for queue_type, key in (("bg", "bgs"), ("dungeon", "dungeons")):
            for row in payload.get(key) or []:
                if not isinstance(row, dict):
                    continue
                roles = row.get("rolesCount") or {}
                queue_rows.append([
                    collected_at,
                    epoch,
                    queue_type,
                    row.get("name") or "",
                    to_int(row.get("queued")),
                    to_int(roles.get("tank")),
                    to_int(roles.get("healer")),
                    to_int(roles.get("dps")),
                    to_int(roles.get("unknown")),
                ])
    except Exception as exc:
        links_ok = 0
        notes.append(f"queues failed: {exc}")

    if online_count == "" and bg_total == "" and dungeon_total == "":
        raise SystemExit("Both endpoints failed; nothing written.")

    append_rows(
        SAMPLES_CSV,
        SAMPLES_HEADER,
        [[
            collected_at,
            epoch,
            online_count,
            online_updated_at,
            bg_total,
            dungeon_total,
            queues_available,
            queues_last_updated,
            links_ok,
            "; ".join(notes),
        ]],
    )
    append_rows(QUEUES_CSV, QUEUES_HEADER, queue_rows)
    print(f"Saved {collected_at}: online={online_count}, bg={bg_total}, dungeons={dungeon_total}")


if __name__ == "__main__":
    main()