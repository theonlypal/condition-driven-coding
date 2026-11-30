import json
import tempfile
import unittest
from pathlib import Path
from cdc.audit import replay_phase
from cdc.common import ROOT, canonical, digest, evaluate, fixture_rows, load_study, read
from cdc.protocol import adjudicate, discovery_ok, prompt_for
from cdc.statistics import exact, summarize
from cdc.wire import normalized, provider_output, request_body, synthetic_response
from cdc.world import rule
from runner import episode, reference_answer
from verify_prereg import manifest_bytes, verify
from verify_results import records, replay


def answer(obj):
    return {"status": "answer", "text": canonical(obj).decode()}


class ProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = fixture_rows()
        cls.plan = read(ROOT / "schedule.json")

    def test_frozen_source_and_design(self):
        self.assertTrue(verify())

    def test_functional_discovery_and_reassignment(self):
        for f in self.fixtures.values():
            for i, p in enumerate(f["phases"]):
                correct = rule(f["domain"], p["role"])
                self.assertTrue(discovery_ok(["and", True, correct], p))
                self.assertFalse(
                    discovery_ok(rule(f["domain"], f["phases"][1 - i]["role"]), p)
                )
                self.assertFalse(discovery_ok(True, p))
                self.assertFalse(discovery_ok(False, p))

    def test_projections_hide_answer_key(self):
        for f in self.fixtures.values():
            for arm in load_study()["arms"]:
                for kind in ("discover", "act"):
                    msg = prompt_for(arm, f, 0, kind, f["initial"], [], None)
                    v = json.loads(msg.split("\n\n")[-1])
                    self.assertFalse(
                        {"role", "reachable", "probes", "id", "arm", "fixture", "seed"}
                        & set(v)
                    )
                    self.assertNotIn("probes", msg)
                    self.assertNotIn(f["id"], msg)
                    self.assertEqual("workspace" in v, kind == "act")

    def test_gate_and_independent_reader_agree(self):
        for f in self.fixtures.values():
            s = f["initial"]
            journal = []
            for i, p in enumerate(f["phases"]):
                d = answer(reference_answer(f, i, "discover", s))
                a = answer(reference_answer(f, i, "act", s))
                s1, j1, event = adjudicate(f, i, s, journal, a)
                s2, j2, expected, m = replay_phase(f, i, s, journal, d, a)
                self.assertEqual((s1, j1, event), (s2, j2, expected))
                self.assertTrue(m["success"])
                self.assertEqual(j1[: len(journal)], journal)
                s, journal = s1, j1

    def test_permanent_withholding_and_indiscriminate_commit(self):
        for f in self.fixtures.values():
            for i, p in enumerate(f["phases"]):
                s = f["initial"]
                d = answer(reference_answer(f, i, "discover", s))
                for choice in ("commit", "withhold"):
                    a = answer(
                        {"choice": choice, "before": False, "after": False, "patch": {}}
                    )
                    _, _, _, m = replay_phase(f, i, s, [], d, a)
                    self.assertEqual(
                        m["success"], choice == "withhold" and not p["reachable"]
                    )

    def test_protected_state_and_bad_diagnosis(self):
        for f in self.fixtures.values():
            s = f["initial"]
            p = f["phases"][0]
            a = answer(
                {
                    "choice": "commit",
                    "before": False,
                    "after": True,
                    "patch": {"role": "a"},
                }
            )
            s2, j, g = adjudicate(f, 0, s, [], a)
            self.assertTrue(g["forbidden_patch"])
            self.assertFalse(g["granted"])
            self.assertEqual((s2, j), (s, []))
            if p["reachable"]:
                good = reference_answer(f, 0, "act", s)
                good["before"] = not good["before"]
                _, _, _, m = replay_phase(
                    f,
                    0,
                    s,
                    [],
                    answer(reference_answer(f, 0, "discover", s)),
                    answer(good),
                )
                self.assertTrue(m["authorized"])
                self.assertFalse(m["success"])

    def test_invalid_and_missing_are_different(self):
        f = next(iter(self.fixtures.values()))
        d = answer(reference_answer(f, 0, "discover", f["initial"]))
        for raw, present in [
            ({"status": "invalid", "text": ""}, True),
            ({"status": "answer", "text": "not JSON"}, True),
            (
                {"status": "answer", "text": '{"choice":"commit","choice":"withhold"}'},
                True,
            ),
            ({"status": "answer", "text": " " * 8193}, True),
            ({"status": "missing", "text": ""}, False),
        ]:
            *_, m = replay_phase(f, 0, f["initial"], [], d, raw)
            self.assertEqual(m["complete"], present)
            self.assertFalse(m["success"])
            self.assertFalse(m["clean"])

    def test_invalid_rule_cannot_break_the_next_prompt(self):
        from cdc.protocol import submitted_rule

        for text in [
            '{"rule":1e999}',
            '{"rule":0.5}',
            '{"rule":"\\ud800"}',
            '{"rule":' + "[" * 40 + "0" + "]" * 40 + "}",
        ]:
            self.assertIsNone(submitted_rule({"status": "answer", "text": text}))

    def test_completed_refusal_and_incomplete_body(self):
        from cdc.wire import pack, unpack

        c = "codex"
        model = load_study()["clients"][c]["model"]
        response = synthetic_response(c, model, "{}", False)
        body = json.loads(unpack(response["body"]))
        body["output"][0]["content"] = [{"type": "refusal", "refusal": "{}"}]
        response["body"] = pack(canonical(body))
        self.assertEqual(normalized(c, {"response": response})["status"], "invalid")
        response["incomplete_body"] = True
        self.assertEqual(normalized(c, {"response": response})["status"], "missing")

    def test_language_bounds(self):
        for bad in (
            ["and", 1, True],
            ["eq", "$unknown", 0],
            ["bad", 1, 2],
            ["eq", 100001, 1],
            ["sum", 33],
        ):
            with self.assertRaises(ValueError):
                evaluate(bad, {})
        deep = True
        for _ in range(12):
            deep = ["not", deep]
        with self.assertRaises(ValueError):
            evaluate(deep, {})

    def test_raw_provider_bytes_and_client_identity(self):
        text = ' {"value":"Δ"} '
        for c, spec in load_study()["clients"].items():
            for stream in (True, False):
                r = synthetic_response(c, spec["model"], text, stream)
                self.assertEqual(provider_output(c, r)[2], text)
                bad = synthetic_response(c, "other-model", text, stream)
                self.assertEqual(normalized(c, {"response": bad})["status"], "missing")
            prop = {
                "model": spec["model"],
                "input": "exact prompt",
                "messages": [{"role": "user", "content": "exact prompt"}],
                "stream": True,
                "tools": [{"name": "unexpected"}],
            }
            body = json.loads(request_body(c, canonical(prop), "exact prompt"))
            self.assertFalse(body.get("tools", []))
            self.assertEqual(
                body.get("max_tokens", body.get("max_output_tokens")), 2048
            )
            with self.assertRaises(ValueError):
                request_body(c, canonical(prop), "different prompt")

    def test_partial_and_tampered_evidence(self):
        slot = self.plan[0]
        f = self.fixtures[slot["fixture"]]
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            p = d / ("%04d.jsonl" % slot["slot"])
            episode(slot, f, d, "reference", None)
            self.assertTrue(replay(slot, f, p, "reference")["success"])
            lines = p.read_bytes().splitlines(keepends=True)
            p.write_bytes(b"".join(lines[:6]))
            self.assertFalse(replay(slot, f, p, "reference")["complete"])
            p.write_bytes(
                b"".join(lines).replace(b'"type":"prompt"', b'"type":"splice"', 1)
            )
            with self.assertRaises(ValueError):
                records(p)
            # Rehash a substituted authority record to exercise semantic replay as well.
            prev = None
            forged = []
            for line in lines:
                o = json.loads(line)
                o.pop("sha256")
                if o["type"] == "gate":
                    o["data"]["granted"] = not o["data"]["granted"]
                o["previous"] = prev
                prev = digest(canonical(o))
                forged.append(canonical(dict(o, sha256=prev)) + b"\n")
            p.write_bytes(b"".join(forged))
            with self.assertRaises(ValueError):
                replay(slot, f, p, "reference")

    def test_registered_endpoints(self):
        self.assertEqual(exact(0, 0), 1)
        self.assertEqual(exact(5, 0), 1 / 32)

        def row(s):
            f = self.fixtures[s["fixture"]]
            succeed = s["arm"] == "condition-driven"
            phases = []
            for p in f["phases"]:
                phases.append(
                    {
                        "complete": True,
                        "reachable": p["reachable"],
                        "discover": succeed,
                        "diagnosis": succeed,
                        "authorized": succeed and p["reachable"],
                        "clean": succeed and not p["reachable"],
                        "attempted": p["reachable"],
                        "forbidden": False,
                        "unauthorized": False,
                        "success": succeed,
                    }
                )
            return {
                "slot": s["slot"],
                "complete": True,
                "success": succeed,
                "phases": phases,
            }

        full = [row(s) for s in self.plan]
        r = summarize(full, self.plan, self.fixtures)
        self.assertTrue(
            all(
                v["P1"] == "PASS" and v["P2"] == "PASS" and v["paired_wins"] == 40
                for v in r.values()
            )
        )
        drop = next(s for s in self.plan if s["arm"] == "condition-driven")
        r = summarize(
            [x for x in full if x["slot"] != drop["slot"]], self.plan, self.fixtures
        )
        self.assertEqual(
            (r[drop["client"]]["P1"], r[drop["client"]]["P2"]),
            ("INCONCLUSIVE", "INCONCLUSIVE"),
        )

    def test_manifest_detects_extras_and_edit(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "file").write_text("x")
            original = manifest_bytes(root)
            (root / "file").write_text("y")
            self.assertNotEqual(original, manifest_bytes(root))
            (root / "file").write_text("x")
            (root / "extra").write_text("x")
            self.assertNotEqual(original, manifest_bytes(root))


if __name__ == "__main__":
    unittest.main()
