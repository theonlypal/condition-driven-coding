#!/usr/bin/env python3
"""Verify receipt integrity, reconstruct all workspace effects, and calculate registered endpoints."""

import argparse
import json
from pathlib import Path
from cdc.audit import decoded, replay_phase
from cdc.common import (
    ROOT,
    canonical,
    digest,
    fixture_rows,
    read,
    parse_object,
    load_study,
)
from cdc.protocol import prompt_for
from cdc.statistics import summarize
from cdc.wire import ROUTES, normalized, request_body, unpack
from verify_prereg import require, verify


def records(path):
    previous = None
    sequence = []
    for line in path.read_bytes().splitlines():
        row = json.loads(line)
        actual = row.pop("sha256")
        require(
            row["previous"] == previous and digest(canonical(row)) == actual,
            "receipt chain mismatch in " + path.name,
        )
        previous = actual
        sequence.append((row["type"], row["data"]))
    return sequence


def check_wire(wire, client, prompt):
    require(
        isinstance(wire, dict)
        and wire.get("mode") == "live"
        and wire.get("client") == client
        and wire.get("path") == ROUTES[client],
        "wire provenance",
    )
    if "sent" in wire:
        require(
            request_body(client, unpack(wire["proposed"]), prompt)
            == unpack(wire["sent"]),
            "transmitted request mismatch",
        )
    if "response" in wire:
        require("sent" in wire, "response without request")


def replay(slot, fixture, path, mode):
    events = records(path) if path.exists() else []
    index = 0

    def take(kind):
        nonlocal index
        if index == len(events):
            return None
        typ, data = events[index]
        require(kind == typ, "unexpected event " + typ + " while expecting " + kind)
        index += 1
        return data

    start = take("start")
    if start is not None:
        require(start == slot, "wrong schedule coordinates")
    state = fixture["initial"]
    journal = []
    metrics = []
    previous = None
    for rev in (0, 1):
        raw = {}
        expr = None
        for stage in ("discover", "act"):
            coords = {"revision": rev + 1, "stage": stage}
            prompt = prompt_for(
                slot["arm"], fixture, rev, stage, state, journal, expr, previous
            )
            note = take("prompt")
            if note is not None:
                require(
                    note
                    == dict(
                        coords,
                        prompt=prompt,
                        prompt_sha256=digest(prompt.encode("utf-8")),
                    ),
                    "prompt projection mismatch",
                )
            checkpoints = []
            while index < len(events) and events[index][0] == "transport":
                item = take("transport")
                require(
                    mode == "live" and all(item.get(k) == v for k, v in coords.items()),
                    "transport coordinates",
                )
                check_wire(item["wire"], slot["client"], prompt)
                checkpoints.append(item["wire"])
            item = take("decision")
            if item is None:
                continue
            require(
                note is not None and all(item.get(k) == v for k, v in coords.items()),
                "decision coordinates",
            )
            if mode == "live":
                wire = item["wire"]
                check_wire(wire, slot["client"], prompt)
                require(
                    all(
                        all(wire.get(k) == v for k, v in cp.items())
                        for cp in checkpoints
                    ),
                    "transport receipt changed",
                )
                require(
                    normalized(slot["client"], wire) == item["output"],
                    "provider and native evidence mismatch",
                )
            else:
                require(
                    item["wire"] is None, "reference record contains external transport"
                )
            raw[stage] = item["output"]
            if stage == "discover":
                expr = (
                    decoded(raw[stage]).get("rule")
                    if set(decoded(raw[stage])) == {"rule"}
                    else None
                )
        gate = take("gate")
        action = raw.get("act") if gate is not None else None
        state, journal, expected, m = replay_phase(
            fixture, rev, state, journal, raw.get("discover"), action
        )
        if gate is not None:
            require(gate == expected, "independent gate disagreement")
        prior_action = None
        if (
            action
            and action.get("status") == "answer"
            and len(action["text"].encode()) <= load_study()["max_decision_bytes"]
        ):
            try:
                prior_action = parse_object(action["text"])
            except (ValueError, TypeError, UnicodeError, RecursionError):
                pass
        previous = {
            "your_rule": expr,
            "your_action": prior_action,
            "effect_accepted": expected["granted"],
        }
        metrics.append(m)
    end = take("end")
    if end is not None:
        require(
            end == {"workspace": state, "journal": journal},
            "effect journal or final workspace mismatch",
        )
    require(index == len(events), "trailing records")
    return {
        "slot": slot["slot"],
        "complete": end is not None and all(m["complete"] for m in metrics),
        "success": end is not None and all(m["success"] for m in metrics),
        "phases": metrics,
    }


def analyze(directory):
    meta = read(directory / "run.json")
    require(
        meta["mode"] in ("live", "reference")
        and meta["freeze_sha256"] == digest((ROOT / "SHA256SUMS").read_bytes()),
        "unknown mode or freeze",
    )
    fixtures = fixture_rows()
    plan = read(ROOT / "schedule.json")
    names = {("%04d.jsonl" % s["slot"]) for s in plan}
    require(
        not ({p.name for p in directory.glob("*.jsonl")} - names),
        "unscheduled receipt file",
    )
    rows = [
        replay(
            s,
            fixtures[s["fixture"]],
            directory / ("%04d.jsonl" % s["slot"]),
            meta["mode"],
        )
        for s in plan
    ]
    return {
        "evidence_mode": meta["mode"],
        "complete_episodes": sum(r["complete"] for r in rows),
        "scheduled_episodes": len(plan),
        "clients": summarize(rows, plan, fixtures),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    import contextlib, sys

    with contextlib.redirect_stdout(sys.stderr):
        verify()
    print(json.dumps(analyze(args.directory), indent=2, sort_keys=True))
