"""Host-side broker for one networkless client process and at most one inference."""

import http.client
import json
import os
import queue
import socket
import subprocess
import threading
import time
import uuid
from .common import canonical, load_study
from .wire import (
    HOSTS,
    ROUTES,
    normalized,
    pack,
    request_body,
    synthetic_response,
    unpack,
)


def exchange(client, body, timeout):
    key = load_study()["clients"][client]["key"]
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream, application/json",
    }
    if client == "codex":
        headers["Authorization"] = "Bearer " + os.environ[key]
    else:
        headers.update(
            {"x-api-key": os.environ[key], "anthropic-version": "2023-06-01"}
        )
    conn = http.client.HTTPSConnection(HOSTS[client], timeout=timeout)
    deadline = time.monotonic() + timeout
    timer = None
    try:
        conn.connect()
        sock = conn.sock

        def stop_read():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(max(0, deadline - time.monotonic()), stop_read)
        timer.daemon = True
        timer.start()
        conn.request("POST", ROUTES[client], body=body, headers=headers)
        r = conn.getresponse()
        kept = {
            k.lower(): v
            for k, v in r.getheaders()
            if k.lower()
            in ("content-type", "date", "request-id", "x-request-id", "retry-after")
        }
        chunks = []
        incomplete = False
        try:
            while True:
                chunk = r.read1(65536)
                if not chunk:
                    break
                chunks.append(chunk)
            incomplete = bool(r.length) or time.monotonic() >= deadline
        except (OSError, http.client.HTTPException):
            incomplete = True
        return {
            "incomplete_body": incomplete,
            "status": r.status,
            "headers": kept,
            "content_type": kept.get("content-type", ""),
            "body": pack(b"".join(chunks)),
        }
    finally:
        if timer:
            timer.cancel()
        conn.close()


def invoke(
    client, prompt, offline_text=None, image_id=None, checkpoint=lambda wire: None
):
    study = load_study()
    name = "cdc-" + uuid.uuid4().hex
    args = [
        "docker",
        "run",
        "--rm",
        "--pull",
        "never",
        "--platform",
        "linux/amd64",
        "-i",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--user",
        "node",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "1536m",
        "--cpus",
        "2",
        "--pids-limit",
        "256",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=384m,mode=1777",
        image_id or study["image"],
    ]
    model = study["clients"][client]["model"]
    wire = {
        "client": client,
        "mode": "offline-client" if offline_text is not None else "live",
        "path": ROUTES[client],
    }
    deadline = time.monotonic() + study["turn_seconds"]
    proc = subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    lines = queue.Queue()
    errors = []

    def receive():
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=receive, daemon=True).start()

    def drain_errors():
        errors.append(proc.stderr.read())

    t = threading.Thread(target=drain_errors, daemon=True)
    t.start()

    def write(obj):
        proc.stdin.write(canonical(obj) + b"\n")
        proc.stdin.flush()

    try:
        write({"client": client, "model": model, "prompt": prompt})
        while True:
            line = lines.get(timeout=max(0.01, deadline - time.monotonic()))
            if line is None:
                break
            m = json.loads(line)
            if m["kind"] == "request":
                if "proposed" in wire or m["path"] != ROUTES[client]:
                    raise ValueError("unexpected request")
                wire["proposed"] = m["body"]
                out = request_body(client, unpack(m["body"]), prompt)
                wire["sent"] = pack(out)
                checkpoint(wire)
                if offline_text is None:
                    reply = exchange(client, out, max(0.1, deadline - time.monotonic()))
                else:
                    reply = synthetic_response(
                        client,
                        model,
                        offline_text,
                        json.loads(out).get("stream", False),
                    )
                wire["response"] = reply
                checkpoint(wire)
                write(reply)
            elif m["kind"] == "done":
                wire["native"] = {k: m[k] for k in ("code", "stdout", "stderr")}
                break
            else:
                raise ValueError(m.get("message", "unexpected worker message"))
    except (
        OSError,
        ValueError,
        KeyError,
        queue.Empty,
        http.client.HTTPException,
    ) as exc:
        wire["transport_error"] = type(exc).__name__ + ": " + str(exc)[:400]
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "rm", "-f", name], capture_output=True, timeout=20
            )
            proc.kill()
            proc.wait()
        t.join(timeout=2)
        if errors and errors[0]:
            wire["worker_stderr"] = pack(errors[0])
        proc.stdout.close()
        proc.stderr.close()
    return normalized(client, wire), wire
