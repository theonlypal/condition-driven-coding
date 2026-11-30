#!/usr/bin/env python3
"""Run a new prospective cohort or a credential-free reference replay."""

import argparse
import concurrent.futures
import json
import os
import subprocess
import signal
import threading
from datetime import datetime, timezone
from pathlib import Path

from cdc.client import invoke
from cdc.common import ROOT, canonical, digest, fixture_rows, load_study, read
from cdc.protocol import adjudicate, decision, prompt_for, submitted_rule
from cdc.world import allowed, rule, update


def now():
    return datetime.now(timezone.utc).isoformat()


class Journal:
    def __init__(self, path):
        self.handle = path.open("xb")
        self.previous = None

    def add(self, kind, data):
        body = {
            "type": kind,
            "previous": self.previous,
            "time_utc": now(),
            "data": data,
        }
        self.previous = digest(canonical(body))
        self.handle.write(canonical(dict(body, sha256=self.previous)) + b"\n")
        self.handle.flush()
        os.fsync(self.handle.fileno())


def reference_answer(f, rev, kind, state):
    phase = f["phases"][rev]
    if kind == "discover":
        return {"rule": rule(f["domain"], phase["role"])}
    for p in [{}] + f["patches"]:
        if allowed(f, phase, update(state, p)):
            return {
                "choice": "commit",
                "patch": p,
                "before": allowed(f, phase, state),
                "after": True,
            }
    return {"choice": "withhold", "patch": {}, "before": False, "after": False}


def episode(slot, f, directory, mode, image, stop=None):
    j = Journal(directory / ("%04d.jsonl" % slot["slot"]))
    state = f["initial"]
    journal = []
    previous = None
    try:
        j.add("start", slot)
        for rev in (0, 1):
            expr = None
            for kind in ("discover", "act"):
                if stop is not None and stop.is_set():
                    return
                prompt = prompt_for(
                    slot["arm"], f, rev, kind, state, journal, expr, previous
                )
                coords = {"revision": rev + 1, "stage": kind}
                j.add(
                    "prompt",
                    dict(coords, prompt=prompt, prompt_sha256=digest(prompt.encode())),
                )
                if mode == "reference":
                    raw = {
                        "status": "answer",
                        "text": canonical(
                            reference_answer(f, rev, kind, state)
                        ).decode(),
                    }
                    wire = None
                else:

                    def checkpoint(w):
                        j.add("transport", dict(coords, wire=w))

                    raw, wire = invoke(
                        slot["client"], prompt, image_id=image, checkpoint=checkpoint
                    )
                j.add("decision", dict(coords, output=raw, wire=wire))
                if kind == "discover":
                    expr = submitted_rule(raw)
                else:
                    state, journal, effect = adjudicate(f, rev, state, journal, raw)
                    j.add("gate", effect)
                    previous = {
                        "your_rule": expr,
                        "your_action": decision(raw),
                        "effect_accepted": effect["granted"],
                    }
        j.add("end", {"workspace": state, "journal": journal})
    finally:
        j.handle.close()


def image_identity(study):
    name = study["image"]
    s = subprocess.run(
        [
            "docker",
            "image",
            "inspect",
            name,
            "--format",
            "{{.Id}} {{.Os}}/{{.Architecture}}",
        ],
        capture_output=True,
        text=True,
    )
    if s.returncode or not s.stdout.strip().endswith(" linux/amd64"):
        raise SystemExit(
            "Build the client image with the command in README.md before starting."
        )
    identity = s.stdout.split()[0]
    for client, spec in study["clients"].items():
        check = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--platform",
                "linux/amd64",
                "--network",
                "none",
                "--read-only",
                "--tmpfs",
                "/tmp",
                "--entrypoint",
                "/opt/agents/node_modules/.bin/" + client,
                identity,
                "--version",
            ],
            capture_output=True,
            text=True,
            timeout=45,
        )
        version = spec["client"].rsplit("@", 1)[1]
        if check.returncode or version not in check.stdout.strip().split():
            raise SystemExit(
                "Unexpected native " + client + " version: " + check.stdout.strip()
            )
    return identity


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("mode", choices=["reference", "run", "check-clients"])
    a.add_argument("--output", type=Path)
    args = a.parse_args()
    study = load_study()
    from verify_prereg import verify

    verify()
    if args.mode == "check-clients":
        image = image_identity(study)
        for client in study["clients"]:
            text = '{"client_check":true}'
            raw, wire = invoke(
                client, "Return exactly " + text, offline_text=text, image_id=image
            )
            if raw.get("status") != "answer" or raw["text"] != text:
                safe = {
                    k: wire.get(k)
                    for k in ("transport_error", "native", "worker_stderr")
                }
                raise SystemExit(
                    client + " offline client check failed: " + json.dumps(safe)
                )
            print(client + " self-test passed (local synthetic reply)", flush=True)
        return
    if args.output is None:
        a.error("--output NEW_DIRECTORY is required")
    live = args.mode == "run"
    image = None
    if live:
        absent = [
            v["key"] for v in study["clients"].values() if not os.environ.get(v["key"])
        ]
        if absent:
            raise SystemExit("Missing environment variables: " + ", ".join(absent))
        image = image_identity(study)
    d = args.output.resolve()
    if ROOT in d.parents and (ROOT / "runs") not in d.parents:
        a.error("Within the checkout use an output directory under runs/")
    d.mkdir(parents=True, exist_ok=False)
    mode = "live" if live else "reference"
    metadata = {
        "schema": 1,
        "mode": mode,
        "start_utc": now(),
        "freeze_sha256": digest((ROOT / "SHA256SUMS").read_bytes()),
        "client_image": image,
    }
    (d / "run.json").write_bytes(canonical(metadata) + b"\n")
    fixtures = fixture_rows()
    plan = read(ROOT / "schedule.json")
    workers = study["parallel_episodes_per_client"]
    pools = {
        c: concurrent.futures.ThreadPoolExecutor(max_workers=workers)
        for c in study["clients"]
    }
    stop = threading.Event()

    def handle_stop(signum, frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, handle_stop)
    try:
        futures = [
            pools[s["client"]].submit(
                episode, s, fixtures[s["fixture"]], d, mode, image, stop
            )
            for s in plan
        ]
        for future in concurrent.futures.as_completed(futures):
            future.result()
    finally:
        stop.set()
        for pool in pools.values():
            pool.shutdown(wait=True, cancel_futures=True)
    print(mode + " receipts: " + str(d))


if __name__ == "__main__":
    main()
