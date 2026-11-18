"""Image bytes the Caretaker's chat logs do not keep: a subagent's own image reads.

A Caretaker subagent that Reads screenshots (a visual-verifier) gets each image
back as base64 in its tool_result. Nothing shows them: the chat renders a
subagent's work only as its Tasks & subagents entry, and the subagent hands its
verdict back as text. Kept, each read costs 300 to 600 KB in memory, on every
SSE replay and in the chat JSONL that each daemon start rescans (the Caretaker
log reached 1.5 GB, 99% of it these images).

Caretaker threads only (applies_to). Normal Woven chats keep every image.
The daemon applies omit_subagent_images to every event a Caretaker run appends
(RunState.append); slim_log applies the same rule to a Caretaker log written
before that. The thread's own tool_result images stay: the chat shows them.
"""
import json
import os

# The Caretaker's manager thread and its workers' transcripts
# (caretaker.WORKER_SECTION), both under <workspace>/.system-chats/.
CARETAKER_SECTIONS = ("caretaker", "caretaker-work")


def applies_to(scope, section) -> bool:
    """Whether a run's chat log drops its subagents' image bytes."""
    return scope == "system" and section in CARETAKER_SECTIONS


def is_caretaker_log(path: str) -> bool:
    """<workspace>/.system-chats/<a Caretaker section>.jsonl"""
    path = os.path.abspath(path)
    name = os.path.basename(path)
    return (os.path.basename(os.path.dirname(path)) == ".system-chats"
            and name.endswith(".jsonl") and name[:-len(".jsonl")] in CARETAKER_SECTIONS)


def omit_subagent_images(sidechain_ids: set, data: dict) -> dict:
    """`sidechain_ids` collects the ids of a subagent's tool calls (sidechain
    tool_use), so a result the CLI did not tag still matches its call. Returns
    `data` itself unless it is a subagent tool_result with images, else a copy
    whose `images` became `omittedImages` ([{mediaType, bytes}] or [{url}]) so
    the transcript still says an image was read."""
    t = data.get("type")
    sidechain = bool(data.get("sidechain") or data.get("parentToolUseId"))
    if t == "tool_use":
        if sidechain and data.get("id"):
            sidechain_ids.add(data["id"])
        return data
    if t != "tool_result" or not data.get("images"):
        return data
    if not (sidechain or data.get("toolUseId") in sidechain_ids):
        return data
    omitted = []
    for im in data["images"] if isinstance(data["images"], list) else []:
        if not isinstance(im, dict):
            continue
        url = im.get("url")
        if isinstance(url, str) and not url.startswith("data:"):
            omitted.append({"url": url})
        else:
            raw = im.get("data") or url or ""
            omitted.append({"mediaType": im.get("mediaType") or "image/png",
                            "bytes": len(raw) * 3 // 4})
    slim = {k: v for k, v in data.items() if k != "images"}
    slim["omittedImages"] = omitted
    return slim


def slim_log(src: str, dst: str = None) -> dict:
    """Stream `src` (a Caretaker chat JSONL, any size) and apply
    omit_subagent_images to every line, per run. Writes the result to `dst`
    when given; never touches `src`. Lines it does not change are copied byte for byte, unparseable ones
    included. Returns {lines, slimmed, images, srcBytes, dstBytes}."""
    ids_by_run = {}
    stats = {"lines": 0, "slimmed": 0, "images": 0, "srcBytes": os.path.getsize(src), "dstBytes": 0}
    out = open(dst, "wb") if dst else None
    try:
        with open(src, "rb") as f:
            for raw in f:
                stats["lines"] += 1
                line = raw
                if b'"tool_use"' in raw or b'"images"' in raw:
                    try:
                        obj = json.loads(raw)
                    except ValueError:
                        obj = None
                    data = obj.get("data") if isinstance(obj, dict) else None
                    if isinstance(data, dict):
                        ids = ids_by_run.setdefault(obj.get("runId"), set())
                        slim = omit_subagent_images(ids, data)
                        if slim is not data:
                            stats["slimmed"] += 1
                            stats["images"] += len(slim["omittedImages"])
                            obj["data"] = slim
                            line = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
                if not line.endswith(b"\n"):
                    line += b"\n"
                stats["dstBytes"] += len(line)
                if out:
                    out.write(line)
    finally:
        if out:
            out.close()
    return stats
