"""Small, read-only adapters for the two pinned CLI reports. No client file access."""

import re
from datetime import datetime


class UnsupportedReport(ValueError):
    """The report cannot support a conclusion."""


def require(condition: object) -> None:
    if not condition:
        raise UnsupportedReport("Unknown or incomplete report")


def count(value: object) -> int:
    if type(value) is not int or value < 0:
        raise UnsupportedReport("Invalid count")
    return value


def single(value: object) -> dict:
    if not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], dict):
        raise UnsupportedReport("Expected one entry")
    return value[0]


def skill_summary(status: dict, diff: dict) -> dict:
    """One project target. Report differences only. Never translate them to edits."""
    require(isinstance(status, dict) and isinstance(diff, dict))
    require(status.get("version") == "0.38.7")
    source = status.get("source")
    if not isinstance(source, dict) or source.get("exists") is not True:
        raise UnsupportedReport("Missing source")
    ignore = source.get("skillignore")
    require(isinstance(ignore, dict) and ignore.get("active") is False)
    require(count(status.get("duplicate_count")) == 0)
    target = single(status.get("targets"))
    comparison = single(diff.get("targets"))
    require(target.get("name") and target["name"] == comparison.get("name"))
    require(target.get("mode") == comparison.get("mode") == "merge")
    require(target.get("skills_enabled") is True and target.get("status") == "merged")
    for record in (target, comparison):
        require(not any(record.get(k) for k in ("include", "exclude", "filter_warnings", "error")))
    items = comparison.get("items")
    if not isinstance(items, list):
        raise UnsupportedReport("Missing skill differences")
    rows = {}
    for entry in items:
        require(isinstance(entry, dict) and entry.get("kind") == "skill")
        name = entry.get("name")
        require(
            isinstance(name, str) and re.fullmatch(r"[a-z0-9-]{1,64}", name) and name not in rows
        )
        # A local-only file can appear as "remove" even though it is outside sync.
        match entry.get("action"), entry.get("is_sync"):
            case "add", True:
                label = "missing"
            case "modify", True:
                label = "review"
            case "remove", False:
                label = "keep local"
            case _:
                label = "unknown"
        rows[name] = label
    require(comparison.get("synced") is (not rows))
    return {
        "source_count": count(status.get("skill_count")),
        "linked_count": count(target.get("synced_count")),
        "differences": rows,
    }


def cost_summary(report: list) -> dict:
    """Keep unknown totals distinct from zero. Never sum today with its history."""
    data = single(report)
    require(count(data.get("schemaVersion")) == 1 and data.get("provider") == "codex")
    require(data.get("currencyCode") == "USD" and count(data.get("historyDays")) == 7)
    require(isinstance(data.get("bucketTimeZone"), str) and data["bucketTimeZone"])
    try:
        stamp = datetime.fromisoformat(data["updatedAt"])
    except (ValueError, TypeError, KeyError) as exc:
        raise UnsupportedReport("Invalid timestamp") from exc
    require(stamp.tzinfo)
    established = data.get("historyCoverageIsEstablished")
    require(isinstance(established, bool))
    period = data.get("history")
    if not isinstance(period, dict):
        raise UnsupportedReport("Missing history")
    coverage = period.get("coverage")
    if not isinstance(coverage, dict):
        raise UnsupportedReport("Missing coverage")
    incomplete = count(period.get("incompleteRequestCount"))
    unpriced = count(coverage.get("unpriced")) + count(coverage.get("unmetered"))
    tokens, cost = period.get("totalTokens"), period.get("costUSD")
    if tokens is not None:
        count(tokens)
    if cost is not None:
        require(type(cost) in (float, int) and 0 <= cost < float("inf"))
    known_price = period.get("provenance") == "listPriceEstimate" or (
        period.get("provenance") == "unknown" and tokens == 0 and cost == 0
    )
    partial = (
        not established
        or incomplete
        or unpriced
        or tokens is None
        or cost is None
        or not known_price
    )
    return {
        "scope": "host",
        "days": 7,
        "zone": data["bucketTimeZone"],
        "as_of": stamp.isoformat(),
        "coverage": "partial" if partial else "complete",
        "tokens": tokens if established else None,
        "estimate_usd": None if partial else cost,
    }
