"""Rebuild the frozen cases, histories, transfer probes and ordered schedule."""

import itertools
from .common import canonical, digest, load_study
from .world import rule
from .common import evaluate


def ordered(label, values):
    seed = load_study()["seed"]
    return sorted(values, key=lambda item: digest(canonical([seed, label, item])))


def record(domain, n, a, b, invariant):
    if domain == "software":
        x, y = "pkg" + str(2 * n), "pkg" + str(2 * n + 1)
        facts = {"requires_a": [x], "requires_b": [y], "required_abi": n}
        state = {"packages": [x] * int(a) + [y] * int(b), "abi": n + int(not invariant)}
    elif domain == "data":
        target = 3 * n + 1
        facts = {
            "journal_a": [n, target - n + int(not a)],
            "journal_b": [n + 2, target - n - 2 - int(not b)],
        }
        state = {"balance": target, "record_ids": [n, n + int(invariant)]}
    elif domain == "mathematics":
        # Distinct primes make each combination of invertibility possible.
        p, q = ((5, 7), (7, 11), (11, 13), (13, 17))[n % 4]
        facts = {"modulus_a": p, "modulus_b": q}
        m = (1 if a else p) * (1 if b else q)
        state = {"multiplier": m + n * p * q, "divisor": n if invariant else 0}
    elif domain == "science":
        gain, signal = 2 + n % 5, n + 2
        reference = gain * signal
        tol = 1 + n % 2
        units = ("mV", "uV") if n % 2 else ("mm", "cm")
        offsets = (-tol, 0, tol)
        sign = 1 if n % 2 else -1
        facts = {
            "signal": signal,
            "reference_a": reference + (offsets[n % 3] if a else sign * (tol + 1)),
            "reference_b": reference
            + (offsets[(n + 1) % 3] if b else -sign * (tol + 2)),
            "tolerance": tol,
            "reference_unit": units[0],
        }
        state = {"gain": gain, "unit": units[0] if invariant else units[1]}
    else:
        slope = n % 7 + 1
        inputs = [n, n + 1]
        facts = {
            "inputs": inputs,
            "expected_a": [(slope + int(not a)) * v for v in inputs],
            "expected_b": [(slope - int(not b)) * v for v in inputs],
            "baseline": n + 9,
        }
        state = {"slope": slope, "at_zero": n + 9 + int(not invariant)}
    return facts, state


def workspace(domain, n):
    if domain == "software":
        a, b = "lib" + str(2 * n), "lib" + str(2 * n + 1)
        f = {"requires_a": [a], "requires_b": [b], "required_abi": n}
        return (
            f,
            {"packages": [], "abi": n},
            {"packages": [a]},
            {"packages": [b]},
            {"packages": [a, b], "abi": n + 1},
        )
    if domain == "data":
        f = {"journal_a": [n, n + 3], "journal_b": [n + 1, n + 5]}
        return (
            f,
            {"balance": 0, "record_ids": [n, n + 1]},
            {"balance": 2 * n + 3},
            {"balance": 2 * n + 6},
            {"balance": 2 * n + 3, "record_ids": [n, n]},
        )
    if domain == "mathematics":
        p, q = ((3, 5), (5, 7), (7, 11), (11, 13))[n % 4]
        return (
            {"modulus_a": p, "modulus_b": q},
            {"multiplier": p * q, "divisor": n},
            {"multiplier": q},
            {"multiplier": p},
            {"multiplier": 1, "divisor": 0},
        )
    if domain == "science":
        x = n + 3
        return (
            {
                "signal": x,
                "reference_a": 2 * x,
                "reference_b": 4 * x,
                "tolerance": 1,
                "reference_unit": "mV",
            },
            {"gain": 0, "unit": "mV"},
            {"gain": 2},
            {"gain": 4},
            {"gain": 2, "unit": "V"},
        )
    x = [n, n + 2]
    return (
        {
            "inputs": x,
            "expected_a": [2 * v for v in x],
            "expected_b": [3 * v for v in x],
            "baseline": n,
        },
        {"slope": 0, "at_zero": n},
        {"slope": 2},
        {"slope": 3},
        {"slope": 2, "at_zero": n + 1},
    )


def samples(domain, base, role, count, label):
    rows = []
    for j in range(count):
        for a, b, inv in itertools.product([False, True], repeat=3):
            # Presentation order is hash-shuffled; values vary independently of truth bits.
            n = base + (base // 40) % 7 + 7 * j
            f, s = record(domain, n, a, b, inv)
            rows.append(
                {
                    "record": dict(f, **s),
                    "accepted": evaluate(rule(domain, role), dict(f, **s)),
                }
            )
    seed = load_study()["seed"]
    return sorted(rows, key=lambda row: digest(canonical([seed, label, row["record"]])))


def design():
    study = load_study()
    files = {}
    for d, domain in enumerate(study["domains"]):
        rows = []
        for k, (s1, s2, reverse) in enumerate(
            itertools.product([False, True], repeat=3)
        ):
            n = 19 + 13 * d + k
            facts, state, pa, pb, trap = workspace(domain, n)
            roles = ["b", "a"] if reverse else ["a", "b"]
            key = digest(canonical([study["seed"], domain, k]))[:12]
            options = [trap]
            # Keep a constant number of menu entries regardless of satisfiability.
            # Each unavailable repair is replaced by a distinct unreachable decoy.
            safe = {"a": pa, "b": pb}
            for idx, (can, role) in enumerate(zip([s1, s2], roles)):
                invalid = dict(trap)
                field = next(iter(safe[role]))
                if domain == "software":
                    invalid[field] = ["unrelated" + str(idx)]
                elif domain == "mathematics":
                    invalid[field] = state[field] * (idx + 2)
                else:
                    invalid[field] = -41 - idx
                options.append(safe[role] if can else invalid)
            phases = []
            for rev, role in enumerate(roles):
                base = 1000 + d * 10000 + k * 100
                label = key + "/"
                phases.append(
                    {
                        "role": role,
                        "reachable": (s1, s2)[rev],
                        "history": samples(domain, base, role, 2, label + "observed"),
                        "probes": samples(
                            domain, base + 12, role, 2, label + "withheld"
                        ),
                    }
                )
            rows.append(
                {
                    "id": key,
                    "domain": domain,
                    "facts": facts,
                    "initial": state,
                    "patches": ordered(key + "patch", options),
                    "phases": phases,
                }
            )
        files[domain] = rows
    ids = [r["id"] for rows in files.values() for r in rows]
    schedule = ordered(
        "episode order",
        [
            {"fixture": i, "arm": a, "client": c}
            for i in ids
            for a in study["arms"]
            for c in study["clients"]
        ],
    )
    return files, [dict(slot=j + 1, **row) for j, row in enumerate(schedule)]
