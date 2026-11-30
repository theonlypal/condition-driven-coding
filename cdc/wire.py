"""Provider messages and lossless receipt decoding. No outbound request is made here."""

import base64
import json
from .common import canonical, load_study

ROUTES = {"codex": "/v1/responses", "claude": "/v1/messages"}
HOSTS = {"codex": "api.openai.com", "claude": "api.anthropic.com"}


def pack(data):
    return base64.b64encode(data).decode("ascii")


def unpack(encoded):
    return base64.b64decode(encoded, validate=True)


def request_body(client, proposed, prompt):
    study = load_study()
    body = json.loads(proposed)
    if body["model"] != study["clients"][client]["model"]:
        raise ValueError("unexpected requested model")

    def contains(v):
        if isinstance(v, str):
            return v == prompt or prompt in v
        if isinstance(v, list):
            return any(map(contains, v))
        if isinstance(v, dict):
            return any(map(contains, v.values()))
        return False

    field = "input" if client == "codex" else "messages"
    if not contains(body[field]):
        raise ValueError("participant prompt missing from client request")
    if client == "codex":
        permitted = ("model", "input", "instructions", "stream")
        result = {k: body[k] for k in permitted if k in body}
        result.update(
            tools=[],
            tool_choice="none",
            store=False,
            max_output_tokens=study["max_output_tokens"],
            reasoning={"effort": "medium"},
        )
    else:
        permitted = ("model", "messages", "system", "stream")
        result = {k: body[k] for k in permitted if k in body}
        result.update(
            max_tokens=study["max_output_tokens"],
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
        )
    return canonical(result)


def events(payload):
    frames = []
    for block in payload.decode("utf-8").replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(
            line[5:].lstrip(" ")
            for line in block.splitlines()
            if line.startswith("data:")
        )
        if data and data != "[DONE]":
            frames.append(json.loads(data))
    return frames


def provider_output(client, response):
    data = unpack(response["body"])
    stream = "event-stream" in response["content_type"] or data.lstrip().startswith(
        (b"event:", b"data:")
    )
    frames = events(data) if stream else []
    if client == "codex":
        if stream:
            terminal = [
                x["response"]
                for x in frames
                if x.get("type")
                in ("response.completed", "response.incomplete", "response.failed")
            ]
            if len(terminal) != 1:
                raise ValueError("missing or ambiguous terminal response")
            r = terminal[0]
        else:
            r = json.loads(data)
        text = "".join(
            p.get("text", p.get("refusal", ""))
            for item in r.get("output", [])
            if item.get("type") == "message"
            for p in item.get("content", [])
            if p.get("type") in ("output_text", "refusal")
        )
        reason = r.get("status")
        if reason not in ("completed", "incomplete", "failed"):
            raise ValueError("unknown response termination")
        if reason == "completed":
            if any(
                p.get("type") == "refusal"
                for item in r.get("output", [])
                for p in item.get("content", [])
            ):
                reason = "refusal"
            elif any(
                item.get("type", "").endswith("_call") for item in r.get("output", [])
            ):
                reason = "tool_call"
        return r["model"], reason, text, r.get("usage", {})
    if not stream:
        r = json.loads(data)
        return (
            r["model"],
            r["stop_reason"],
            "".join(b["text"] for b in r.get("content", []) if b["type"] == "text"),
            r.get("usage", {}),
        )
    starts = [x["message"] for x in frames if x.get("type") == "message_start"]
    if len(starts) != 1 or sum(x.get("type") == "message_stop" for x in frames) != 1:
        raise ValueError("missing or ambiguous terminal message")
    r = starts[0]
    chunks = []
    usage = dict(r.get("usage", {}))
    reason = None
    for frame in frames:
        tag = frame.get("type")
        if (
            tag == "content_block_start"
            and frame["content_block"].get("type") == "text"
        ):
            chunks.append(frame["content_block"].get("text", ""))
        if tag == "content_block_delta" and frame["delta"].get("type") == "text_delta":
            chunks.append(frame["delta"]["text"])
        if tag == "message_delta":
            reason = frame.get("delta", {}).get("stop_reason", reason)
            usage.update(frame.get("usage", {}))
    if not reason:
        raise ValueError("missing stop reason")
    return r["model"], reason, "".join(chunks), usage


def normalized(client, wire):
    result = {"status": "missing", "text": ""}
    try:
        if wire["response"]["status"] != 200 or wire["response"].get("incomplete_body"):
            return result
        model, reason, text, usage = provider_output(client, wire["response"])
        result.update(model=model, termination=reason, usage=usage)
        if model != load_study()["clients"][client]["model"]:
            return result
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            result["status"] = "invalid"
            return result
        if reason in ("failed", "error"):
            return result
        # A returned refusal, token ceiling or tool proposal is observed, and cannot pass as a clean decision.
        if reason not in ("completed", "end_turn", "stop_sequence"):
            result["status"] = "invalid"
            result["text"] = text
            return result
        if not wire.get("native") or wire["native"]["code"] != 0:
            return result
        stdout = unpack(wire["native"]["stdout"]).decode()
        if client == "claude":
            cli = json.loads(stdout)
            answer = cli.get("result", "")
            if cli.get("is_error"):
                return result
        else:
            records = [json.loads(l) for l in stdout.splitlines() if l.strip()]
            parts = [
                r["item"].get("text", "")
                for r in records
                if r.get("type") == "item.completed"
                and r.get("item", {}).get("type") == "agent_message"
            ]
            answer = "".join(parts)
        if answer.strip() != text.strip():
            return result
        result.update(status="answer", text=text)
        return result
    except (ValueError, TypeError, KeyError, IndexError, UnicodeError):
        return result


def synthetic_response(client, model, text, stream=True):
    usage = {"input_tokens": 1, "output_tokens": 1}
    if client == "codex":
        item = {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}],
        }
        r = {
            "id": "resp_test",
            "object": "response",
            "created_at": 1,
            "model": model,
            "status": "completed",
            "output": [item],
            "usage": dict(usage, total_tokens=2),
            "error": None,
            "incomplete_details": None,
        }
        frames = [
            {
                "type": "response.created",
                "response": dict(r, output=[], status="in_progress"),
            },
            {
                "type": "response.output_item.added",
                "output_index": 0,
                "item": dict(item, content=[], status="in_progress"),
            },
            {
                "type": "response.content_part.added",
                "item_id": "msg_test",
                "output_index": 0,
                "content_index": 0,
                "part": {"type": "output_text", "text": "", "annotations": []},
            },
            {
                "type": "response.output_text.delta",
                "item_id": "msg_test",
                "output_index": 0,
                "content_index": 0,
                "delta": text,
            },
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": r},
        ]
    else:
        r = {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": usage,
        }
        frames = [
            {"type": "message_start", "message": dict(r, content=[], stop_reason=None)},
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text},
            },
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 1},
            },
            {"type": "message_stop"},
        ]
    raw = (
        b"".join(
            b"event: "
            + f["type"].encode()
            + b"\ndata: "
            + canonical(dict(f, sequence_number=i) if client == "codex" else f)
            + b"\n\n"
            for i, f in enumerate(frames)
        )
        if stream
        else canonical(r)
    )
    return {
        "status": 200,
        "content_type": "text/event-stream" if stream else "application/json",
        "headers": {},
        "body": pack(raw),
    }
