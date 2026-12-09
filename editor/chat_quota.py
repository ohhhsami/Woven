"""Subscription windows and terminal CLI diagnostics used by chat Auto routing."""
import datetime as dt
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# A generic 429, RESOURCE_EXHAUSTED, or rate_limit_error can be a short throttle.
_HARD = re.compile(
    r"you(?:['’]ve| have) hit your (?:usage |session |weekly |daily |monthly |5-hour )?limit\b"
    r"|(?:usage|session|weekly|daily|monthly|5.hour) limit (?:reached|exceeded)\b"
    r"|insufficient[_ ]quota\b|exceeded your current quota\b|credit balance is too low\b"
    r"|exhausted your (?:daily |weekly |monthly )?quota\b|exhausted your capacity on this model\b"
    r"|(?:daily|weekly|monthly) quota (?:exceeded|exhausted)\b", re.I)
_TRANSIENT = re.compile(r"temporar|not your usage limit|per[ _-](?:second|minute)|requests/min|tokens/min|\bretrying\b|\breconnecting\b", re.I)


def blocked(runtime, rows, observed, now, sampled_at, ttl, model=None):
    if any(isinstance(until, (int, float)) and until > now
           for until in (observed.get(runtime), observed.get(f"{runtime}:{model}"))):
        return True
    # With multiple credential sources we cannot know which one the binary uses.
    # An exhausted secondary login alone cannot rule out the runtime.
    sources = [row for row in rows if row.get("runtime") == runtime]

    def spent(window):
        key = window.get("key", "")
        scope = key.removeprefix("weekly_")
        if key not in ("session", "weekly", "daily", "monthly") and not (
                key.startswith("weekly_") and scope and scope in (model or "").lower()):
            return False
        reset = window.get("resetsAt")
        return ((window.get("usedPct") or 0) >= 100
                and (reset / 1000 > now if reset is not None else sampled_at + ttl > now))
    return bool(sources) and all(any(spent(w) for w in row.get("windows", [])) for row in sources)


def _message(value):
    if isinstance(value, dict):
        return _message(value.get("message") or value.get("data") or value.get("error"))
    return value.strip()[:1600] if isinstance(value, str) else ""


def diagnostic(value, failure):
    msg = _message(value)
    if _TRANSIENT.search(msg):
        return None
    if isinstance(value, dict) and value.get("codexErrorInfo") == "usageLimitExceeded":
        return msg or "Usage limit reached"
    lead = re.sub(r"^(?:■\s*|ERROR:\s*)?(?:Claude AI\s+)?", "", msg, flags=re.I)
    # Account unusable (payment past due): the CLI closes this turn as a plain
    # "done" with no error flag and no reset time, so match the message start only.
    if re.match(r"(?:Claude Code )?can['’]?t use your (?:Claude )?subscription\b", lead, re.I):
        return msg.splitlines()[0]
    if failure:
        hard = _HARD.search(msg) or (
            re.search(r"quota (?:exceeded|exhausted)", msg, re.I)
            and re.search(r"\b(?:per day|daily|weekly|monthly|resets?)\b", msg, re.I))
    else:
        hard = _HARD.match(lead) and (
            msg.startswith(("ERROR:", "■")) or re.search(r"\bresets?\b|\|\d{10}$", lead, re.I))
    return msg.splitlines()[0] if hard else None


def terminal_limit(events):
    """Return (user seq, diagnostic, structured reset) for the latest failed turn."""
    hit = None
    reset = None
    for ev in reversed(events):
        kind, data = ev["type"], ev.get("data") or {}
        if kind in ("user_message", "tool_answer"):
            return (ev["seq"], hit, reset) if hit else None
        if not isinstance(data, dict):
            continue
        if kind == "status" and data.get("label") in ("model changed", "resumed"):
            return None
        if data.get("stale") or data.get("sidechain") or data.get("parentToolUseId"):
            continue
        if kind not in ("agent", "stderr", "error"):
            continue
        if reset is None and data.get("quotaReset") is not None:
            reset = data["quotaReset"]
        if not hit and data.get("quotaWindow"):
            window = {"five_hour": "Session", "seven_day": "Weekly"}.get(data["quotaWindow"], data["quotaWindow"])
            hit = window.capitalize() + " limit reached"
        if hit:
            continue
        typ = data.get("type")
        terminal = typ == "status" and data.get("label") in ("done", "error")
        if terminal:
            value = data.get("result")
        elif kind in ("error", "stderr") or typ == "error":
            value = data.get("message") or data.get("text")
        elif typ in ("text_delta", "raw"):
            value = data.get("delta") or data.get("text")
        elif typ in ("tool_use", "tool_result", "thinking_delta"):
            return None
        else:
            continue
        failure = kind in ("error", "stderr") or typ == "error" or (
            terminal and (data.get("isError") or data.get("label") == "error"))
        hit = diagnostic(value, failure)
        if not hit and _message(value):
            if terminal and failure and not _TRANSIENT.search(_message(value)):
                # Drivers can follow the actual error with a generic failure.
                continue
            return None
    return None


def reset_time(message, structured, now, ttl):
    """Use the CLI's reset when supplied. Bound an undated report by its window."""
    if isinstance(structured, (int, float)) and structured > 0:
        return structured / 1000 if structured > 1e10 else structured
    epoch = re.search(r"\|(\d{10})\b", message)
    if epoch:
        return int(epoch[1])
    relative = re.search(r"(?:reset\w*|try again) (?:in|after)\s+"
                         r"(?:(\d+)\s*d(?:ays?)?\s*)?(?:(\d+)\s*h(?:ours?)?\s*)?"
                         r"(?:(\d+)\s*m(?:in(?:utes?)?)?\s*)?(?:(\d+)\s*s(?:ec(?:onds?)?)?)?", message, re.I)
    if relative and any(relative.groups()):
        return now + sum(int(n or 0) * unit for n, unit in zip(relative.groups(), (86400, 3600, 60, 1)))
    clock = re.search(r"(?:resets?|will reset|try again)\s+(?:(tomorrow|[A-Za-z]{3,9} \d{1,2})\s+)?(?:at\s+)?"
                      r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b(?:\s*\(([\w/+_-]+)\))?", message, re.I)
    if clock:
        try:
            day, hour, minute, ampm, zone = clock.groups()
            tz = ZoneInfo(zone) if zone else None
            local = dt.datetime.fromtimestamp(now, tz)
            hour = int(hour) if not ampm else int(hour) % 12 + 12 * (ampm.lower() == "pm")
            when = local.replace(hour=hour, minute=int(minute or 0), second=0, microsecond=0)
            if day and day.lower() == "tomorrow":
                when += dt.timedelta(days=1)
            elif day:
                month, date = day.split()
                when = when.replace(month=dt.datetime.strptime(month[:3], "%b").month, day=int(date))
                if when < local and when.month < local.month:
                    when = when.replace(year=when.year + 1)
            elif when < local:
                when += dt.timedelta(days=1)
            return when.timestamp()
        except (ValueError, ZoneInfoNotFoundError):
            pass
    for word, seconds in (("weekly", 604800), ("daily", 86400), ("session|5.hour|five.hour", 18000)):
        if re.search(word, message, re.I):
            return now + seconds
    return now + ttl
