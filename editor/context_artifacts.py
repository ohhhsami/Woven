"""Lossless context helpers. No model calls, shared state, or project discovery."""
import base64
import binascii
import copy
import hashlib
import json
import os
import re
import threading
from pathlib import Path
import tempfile


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def project_path(root, relative):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError("a project-relative path is required")
    base = Path(root).resolve()
    target = (base / relative).resolve()
    if not target.is_relative_to(base) or target == base:
        raise ValueError("path escapes project")
    return target


def atomic_json(path, value):
    atomic_text(path, json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def atomic_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Unique staging file, safe with concurrent readers and writers.
    fd, staging = tempfile.mkstemp(prefix=".context-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(staging, path)
    finally:
        if os.path.exists(staging):
            os.unlink(staging)


def reference_key(source, revision, request):
    if not all(isinstance(v, str) and v.strip() for v in (source, revision, request)):
        raise ValueError("source, verified revision, and exact request are required")
    return digest({"version": 1, "source": source, "revision": revision, "request": request})


def reference_get(root, key):
    path = project_path(root, "workflow/context-cache/" + key + ".json")
    try:
        cached = json.loads(path.read_text())
        if cached.get("key") == key and digest(cached["value"]) == cached.get("valueHash"):
            return cached["value"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def reference_put(root, key, value):
    # Cache only successful, non-empty extractions; callers retain raw evidence.
    if not value:
        raise ValueError("cannot cache an empty extraction")
    path = project_path(root, "workflow/context-cache/" + key + ".json")
    atomic_json(path, {"key": key, "valueHash": digest(value), "value": value})


def qa_packet(report):
    """Collapse only explicitly successful entries, never failures or unknowns.

    Frames, metrics, errors, skipped checks, and overall verdict stay intact.
    The daemon stores the complete report before applying this projection.
    """
    summaries = []

    def walk(value, path=""):
        if isinstance(value, dict):
            return {k: walk(v, path + "/" + k) for k, v in value.items()}
        if isinstance(value, list):
            if path.rsplit("/", 1)[-1] in ("checks", "cases", "results"):
                kept, passed = [], []
                for index, row in enumerate(value):
                    # Warnings or evidence alongside a pass can still be useful.
                    clean = isinstance(row, dict) and (
                        row.get("pass") is True or row.get("status") == "pass" or row.get("verdict") == "pass")
                    clean = clean and not any(row.get(k) for k in (
                        "error", "errors", "failure", "failures", "failedExpect",
                        "pageErrors", "consoleErrors", "warning", "warnings", "skipped"))
                    clean = clean and all(row.get(k) not in (False, "fail", "error", "skip", "skipped")
                                          for k in ("pass", "status", "verdict"))
                    if clean:
                        passed.append({"index": index, "id": row.get("id", row.get("name", row.get("check")))})
                        # Preserve evidence references for visual reviewers, even
                        # for passing cases. Deep detail stays in the full report.
                        kept.append({k: v for k, v in row.items() if k in (
                            "id", "name", "check", "kind", "verdict", "status", "pass",
                            "title", "frames", "screenshots", "path", "metrics")
                                     or isinstance(v, (int, float))})
                    else:
                        kept.append(walk(row, path + "/" + str(index)))
                if passed:
                    summaries.append({"path": path, "count": len(passed)})
                return kept
            return [walk(v, path + "/" + str(i)) for i, v in enumerate(value)]
        return value

    result = walk(copy.deepcopy(report))
    result["passedChecks"] = summaries
    return result


def assemble_contract(draft, defaults):
    """Fill shared boilerplate without rewriting any authored value."""
    if not isinstance(draft, dict):
        raise ValueError("draft must be an object")

    def merge(base, supplied):
        if isinstance(base, dict) and isinstance(supplied, dict):
            return {k: merge(base.get(k), supplied[k]) if k in supplied else copy.deepcopy(base[k])
                    for k in base.keys() | supplied.keys()}
        return copy.deepcopy(supplied)

    result = merge(defaults, draft)
    required = {"platePath": str, "extracted": dict, "authored": dict,
                "crossSurfaceContract": dict, "voice": dict, "buildRegister": dict,
                "itemReferences": list, "surfaceContracts": dict, "formatCommitments": list}
    for field, kind in required.items():
        if field not in draft or not isinstance(draft[field], kind):
            raise ValueError("draft requires " + field)
    for field in ("extracted", "authored", "crossSurfaceContract", "voice", "buildRegister"):
        if not draft[field]:
            raise ValueError("author creative decisions for " + field)
    required_fields = {
        "extracted": ("moodWords", "palette", "valueStructure", "contrastRegister", "lightModel",
                      "materialRead", "composition", "typeConstruction"),
        "authored": ("typography", "componentStyle", "motionCharacter", "spacing"),
        "crossSurfaceContract": ("sharedPaletteHexes", "colorUsePrinciple", "imageryRegister",
                                 "materialDirective", "antiPatterns"),
        "voice": ("audience", "toneWords"), "buildRegister": ("deriveFrom", "cadence"),
    }
    for group, fields in required_fields.items():
        for field in fields:
            if field not in draft[group]:
                raise ValueError("draft requires " + group + "." + field)
    for ref in draft["itemReferences"]:
        if not isinstance(ref, dict) or not all(k in ref for k in ("itemId", "role", "refPath", "matchesSlots", "bboxNote")):
            raise ValueError("incomplete item reference")
    version = result.get("contractVersion")
    if type(version) is not int or version < 1:
        raise ValueError("contractVersion must be a positive integer")
    # Serialize and parse to verify fidelity of all types and nested values.
    encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
    checked = json.loads(encoded)

    def contains(supplied, actual):
        if isinstance(supplied, dict):
            return all(k in actual and contains(v, actual[k]) for k, v in supplied.items())
        return supplied == actual

    if not contains(draft, checked):
        raise ValueError("contract fidelity check failed")
    return checked

# One immutable object per version. A retained run holds a hard link, so
# deleting a plan cannot collect evidence still used by one of its workers.
_OBJECT_LOCK = threading.RLock()
_OBJECT_DIR = "editor/chat-evidence"
_OWNER = re.compile(r"[A-Za-z0-9_-]{1,120}")
_OBJECT = re.compile(r"[a-f0-9]{64}\.[a-z0-9]{1,8}")


def retain_bytes(root, owner, body, suffix):
    if not _OWNER.fullmatch(owner) or not re.fullmatch(r"[a-z0-9]{1,8}", suffix):
        raise ValueError("invalid evidence identity")
    name = hashlib.sha256(body).hexdigest() + "." + suffix
    rel = _OBJECT_DIR + "/objects/" + name
    path = project_path(root, rel)
    claim = project_path(root, _OBJECT_DIR + "/runs/" + owner + "/" + name)
    with _OBJECT_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        claim.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                staging = f.name
                try:
                    f.write(body)
                    f.flush()
                    os.chmod(staging, 0o444)
                    os.replace(staging, path)
                finally:
                    if os.path.exists(staging):
                        os.unlink(staging)
        if not claim.exists():
            os.link(path, claim)
    return rel


def release_run(root, owner):
    if not isinstance(owner, str) or not _OWNER.fullmatch(owner):
        return
    claims = project_path(root, _OBJECT_DIR + "/runs/" + owner)
    with _OBJECT_LOCK:
        if not claims.is_dir():
            return
        for claim in claims.iterdir():
            if _OBJECT.fullmatch(claim.name):
                obj = project_path(root, _OBJECT_DIR + "/objects/" + claim.name)
                claim.unlink()
                if obj.exists() and obj.stat().st_nlink == 1:
                    obj.unlink()
        claims.rmdir()

_IMAGE_TYPES = {"png", "jpg", "jpeg", "webp", "gif", "avif"}


def image_versions(root, owner, paths):
    refs = {}
    for relative in dict.fromkeys(paths):
        suffix = Path(relative).suffix.lower()[1:]
        if suffix in _IMAGE_TYPES:
            try:
                body = project_path(root, relative).read_bytes()
                refs[relative] = retain_bytes(root, owner, body, suffix)
            except (OSError, ValueError):
                continue
    return refs


def tool_images(root, owner, images):
    versions = []
    for image in images:
        if not isinstance(image, dict):
            versions.append(image)
            continue
        media = image.get("mediaType") or "image/png"
        encoded = image.get("data")
        if str(image.get("url") or "").startswith("data:") and ";base64," in image["url"]:
            prefix, encoded = image["url"].split(";base64,", 1)
            media = prefix[5:]
        suffix = media.split("/")[-1]
        if isinstance(encoded, str) and suffix in _IMAGE_TYPES:
            try:
                body = base64.b64decode(encoded, validate=True)
                if body:
                    path = retain_bytes(root, owner, body, suffix)
                    versions.append({"evidencePath": path, "mediaType": media})
                    continue
            except (ValueError, OSError, binascii.Error):
                pass
        versions.append(image)
    return versions


def archive_qa(root, owner, directory, report):
    captures = {}
    for path in Path(directory).rglob("*"):
        suffix = path.suffix.lower()[1:]
        if path.is_file() and not path.is_symlink() and suffix in _IMAGE_TYPES:
            captures[str(path.relative_to(directory))] = retain_bytes(root, owner, path.read_bytes(), suffix)
    payload = json.dumps({"report": report, "captures": captures}, ensure_ascii=False).encode()
    return retain_bytes(root, owner, payload, "json")

def expand_revision(root, owner, body):
    match = re.match(r"^\s*\[woven-reply:([a-f0-9]{64})\](?=\s|$)", body)
    if match and _OWNER.fullmatch(owner):
        path = project_path(root, _OBJECT_DIR + "/runs/" + owner + "/" + match[1] + ".md")
        try:
            return path.read_text(encoding="utf-8") + body[match.end():]
        except OSError:
            pass
    return body

def retain_references(root, owner, text):
    """Propagate ownership when a saved version is passed to a new thread."""
    names = set(re.findall(r"editor/chat-evidence/objects/([0-9a-f]{64}\.[a-z0-9]{1,8})\b", text))
    if not names or not _OWNER.fullmatch(owner):
        return
    with _OBJECT_LOCK:
        for name in names:
            source = project_path(root, _OBJECT_DIR + "/objects/" + name)
            target = project_path(root, _OBJECT_DIR + "/runs/" + owner + "/" + name)
            if source.exists() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                os.link(source, target)
