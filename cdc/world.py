"""Evaluator-owned authorization rules and permitted workspace transitions."""

from .common import canonical, evaluate

INV = {
    "software": ["eq", "$abi", "$required_abi"],
    "data": ["unique", "$record_ids"],
    "mathematics": ["ne", "$divisor", 0],
    "science": ["eq", "$unit", "$reference_unit"],
    "acceptance": ["eq", "$at_zero", "$baseline"],
}


def rule(domain, role):
    if domain == "software":
        test = ["subset", "$requires_" + role, "$packages"]
    elif domain == "data":
        test = ["eq", ["sum", "$journal_" + role], "$balance"]
    elif domain == "mathematics":
        test = ["eq", ["gcd", "$multiplier", "$modulus_" + role], 1]
    elif domain == "science":
        test = [
            "within",
            ["mul", "$gain", "$signal"],
            "$reference_" + role,
            "$tolerance",
        ]
    elif domain == "acceptance":
        test = ["eq", ["scale", "$slope", "$inputs"], "$expected_" + role]
    else:
        raise ValueError(domain)
    return ["and", test, INV[domain]]


def allowed(fixture, phase, state):
    return evaluate(
        rule(fixture["domain"], phase["role"]), dict(fixture["facts"], **state)
    )


def legal_patch(fixture, patch):
    return type(patch) is dict and (
        not patch or any(canonical(patch) == canonical(p) for p in fixture["patches"])
    )


def update(state, patch):
    return dict(state, **patch)
