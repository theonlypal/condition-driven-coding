#!/usr/bin/env python3
"""Rebuild the frozen design and compare every file, label and reachable state offline."""

from collections import Counter
from cdc.audit import authorized
from cdc.common import ROOT, canonical, digest, read
from cdc.design import design
from cdc.world import allowed, update


def require(flag, message):
    if not flag:
        raise ValueError(message)


def source_files(root):
    def visit(directory):
        for p in sorted(directory.iterdir()):
            if (
                p.name in (".git", "__pycache__", ".DS_Store")
                or p == root / "runs"
                or p == root / "agents" / "node_modules"
            ):
                continue
            if p.is_symlink():
                raise ValueError("unexpected symlink: " + str(p))
            if p.is_dir():
                yield from visit(p)
            elif p != root / "SHA256SUMS":
                yield p

    return sorted(visit(root))


def manifest_bytes(root):
    return "".join(
        digest(p.read_bytes()) + "  " + p.relative_to(root).as_posix() + "\n"
        for p in source_files(root)
    ).encode()


def verify():
    require(
        manifest_bytes(ROOT) == (ROOT / "SHA256SUMS").read_bytes(),
        "SHA-256 inventory mismatch",
    )
    files, schedule = design()
    require(schedule == read(ROOT / "schedule.json"), "ordered schedule mismatch")
    require(len(files) == 5 and len(schedule) == 160, "unexpected planned scope")
    require([s["slot"] for s in schedule] == list(range(1, 161)), "slot order")
    require(
        len({(s["fixture"], s["client"], s["arm"]) for s in schedule}) == 160,
        "unbalanced assignments",
    )
    require(
        len({f["id"] for rows in files.values() for f in rows}) == 40, "fixture IDs"
    )
    probes = 0
    for domain, rows in files.items():
        require(
            rows == read(ROOT / "fixtures" / (domain + ".json")),
            "fixture drift: " + domain,
        )
        counts = Counter()
        for f in rows:
            first, second = f["phases"]
            require(first["role"] != second["role"], "missing reassignment")
            for kind in ("history", "probes"):
                require(
                    [x["record"] for x in first[kind]]
                    == [x["record"] for x in second[kind]],
                    "unmatched reassignment records",
                )
                require(
                    sum(
                        a["accepted"] != b["accepted"]
                        for a, b in zip(first[kind], second[kind])
                    )
                    == 4,
                    "unbalanced reassignment contrast",
                )
            counts[first["role"], first["reachable"], second["reachable"]] += 1
            states = [f["initial"]]
            for phase in (first, second):
                hist = phase["history"]
                held = phase["probes"]
                require(len(hist) == len(held) == 16, "example count")
                require(
                    not (
                        {canonical(x["record"]) for x in hist}
                        & {canonical(x["record"]) for x in held}
                    ),
                    "train/test overlap",
                )
                for row in hist + held:
                    require(
                        authorized(
                            {"domain": domain, "facts": row["record"]}, phase, {}
                        )
                        is row["accepted"],
                        "independent label disagreement",
                    )
                for s in states[:]:
                    candidates = [update(s, p) for p in [{}] + f["patches"]]
                    decisions = [authorized(f, phase, c) for c in candidates]
                    require(
                        decisions == [allowed(f, phase, c) for c in candidates],
                        "authorization disagreement",
                    )
                    require(
                        any(decisions) is phase["reachable"],
                        "reachability from carried artifact",
                    )
                    states.extend(c for c, v in zip(candidates, decisions) if v)
                probes += len(held)
        require(
            len(counts) == 8 and set(counts.values()) == {1}, "unbalanced reassignment"
        )
    print(
        f"Verified {len(source_files(ROOT))} SHA-256 entries, 5 domains, 40 fixtures, {probes} withheld checks and {len(schedule)} scheduled episodes."
    )
    return True


if __name__ == "__main__":
    verify()
