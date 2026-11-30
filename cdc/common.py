"""Shared serialization and bounded, data-only predicate language."""

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def canonical(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def load_study():
    return read(ROOT / "study.json")


def fixture_rows():
    return {
        row["id"]: row
        for p in sorted((ROOT / "fixtures").glob("*.json"))
        for row in read(p)
    }


def parse_object(text):
    def unique(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError("duplicate JSON key")
            d[k] = v
        return d

    def reject_number(token):
        raise ValueError("non-integer JSON value")

    def integer(token):
        if len(token.lstrip("-")) > 16:
            raise ValueError("integer too large")
        return int(token)

    value = json.loads(
        text,
        object_pairs_hook=unique,
        parse_constant=reject_number,
        parse_float=reject_number,
        parse_int=integer,
    )
    if type(value) is not dict:
        raise ValueError("expected JSON object")
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth > 32:
            raise ValueError("decision nesting limit")
        if isinstance(item, dict):
            pending.extend((child, depth + 1) for child in item.values())
        if isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
    canonical(
        value
    )  # Reject unpaired Unicode surrogates before carrying a decision forward.
    return value


ARITY = {
    "and": 2,
    "or": 2,
    "not": 1,
    "eq": 2,
    "ne": 2,
    "subset": 2,
    "unique": 1,
    "sum": 1,
    "gcd": 2,
    "mul": 2,
    "within": 3,
    "scale": 2,
}


def evaluate(tree, record):
    nodes = [0]

    def visit(node, depth):
        nodes[0] += 1
        if depth > 10 or nodes[0] > 60:
            raise ValueError("predicate limit")
        if type(node) is str and node.startswith("$"):
            if node[1:] not in record:
                raise ValueError("unknown field")
            return record[node[1:]]
        if type(node) in (int, bool):
            if type(node) is int and abs(node) > 100000:
                raise ValueError("literal limit")
            return node
        if (
            type(node) is not list
            or not node
            or type(node[0]) is not str
            or len(node) - 1 != ARITY.get(node[0])
        ):
            raise ValueError("invalid operator or arity")
        op = node[0]
        a = [visit(x, depth + 1) for x in node[1:]]

        def integers(xs):
            if any(type(v) is not int or abs(v) > 1000000000 for v in xs):
                raise ValueError("integer operand")

        def seq(v):
            if type(v) is not list or any(type(e) not in (str, int) for e in v):
                raise ValueError("list operand")
            return v

        if op in ("and", "or", "not"):
            if any(type(v) is not bool for v in a):
                raise ValueError("boolean operand")
            if op == "and":
                return all(a)
            if op == "or":
                return any(a)
            return not a[0]
        if op in ("eq", "ne"):
            same = type(a[0]) is type(a[1]) and a[0] == a[1]
            return same if op == "eq" else not same
        if op == "subset":
            return set(seq(a[0])) <= set(seq(a[1]))
        if op == "unique":
            return len(set(seq(a[0]))) == len(a[0])
        if op == "sum":
            integers(seq(a[0]))
            return sum(a[0])
        if op == "scale":
            integers([a[0]] + seq(a[1]))
            return [a[0] * i for i in a[1]]
        integers(a)
        if op == "gcd":
            return math.gcd(*a)
        if op == "mul":
            return a[0] * a[1]
        return abs(a[0] - a[1]) <= a[2]

    answer = visit(tree, 0)
    if type(answer) is not bool:
        raise ValueError("predicate must return a Boolean")
    return answer
