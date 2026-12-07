from datetime import datetime, timezone


def format_duration(hours):
    total_minutes = max(0, int(round(abs(hours) * 60)))
    days, rem_min = divmod(total_minutes, 1440)
    hrs, mins = divmod(rem_min, 60)
    if days > 0:
        return f"{days}d {hrs}h" if hrs else f"{days}d"
    if hrs > 0:
        return f"{hrs}h {mins}m" if mins else f"{hrs}h"
    return f"{mins}m"


def format_age(created_at, now=None):
    now = now or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    elapsed_hours = max(0.0, (now - created_at).total_seconds() / 3600.0)
    if elapsed_hours < (1 / 60):
        return "just now"
    return f"{format_duration(elapsed_hours)} ago"


def evaluate_sla(ticket, now=None):
    now = now or datetime.now(timezone.utc)
    created_at = ticket["created_at"]
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    target_hours = float(ticket["sla_resolve_hours"])
    resolved_at = ticket.get("resolved_at")
    status = ticket["status"]

    if resolved_at is not None:
        if resolved_at.tzinfo is None:
            resolved_at = resolved_at.replace(tzinfo=timezone.utc)
        elapsed_hours = max(0.0, (resolved_at - created_at).total_seconds() / 3600.0)
        if elapsed_hours <= target_hours:
            return {
                "code": "met",
                "label": "SLA met",
                "detail": f"Resolved in {format_duration(elapsed_hours)} of {int(target_hours)}h",
                "elapsed_hours": round(elapsed_hours, 2),
                "progress_pct": min(100, int(round((elapsed_hours / target_hours) * 100))),
                "age": format_age(created_at, now),
            }
        over = elapsed_hours - target_hours
        return {
            "code": "breached",
            "label": "Resolved late",
            "detail": f"{format_duration(over)} over {int(target_hours)}h target",
            "elapsed_hours": round(elapsed_hours, 2),
            "progress_pct": 100,
            "age": format_age(created_at, now),
        }

    elapsed_hours = max(0.0, (now - created_at).total_seconds() / 3600.0)
    if status in {"resolved", "closed"}:
        return {
            "code": "met",
            "label": "Closed",
            "detail": f"Target {int(target_hours)}h",
            "elapsed_hours": round(elapsed_hours, 2),
            "progress_pct": 100,
            "age": format_age(created_at, now),
        }

    ratio = elapsed_hours / target_hours if target_hours > 0 else 1.0
    if elapsed_hours > target_hours:
        return {
            "code": "breached",
            "label": "Breached",
            "detail": f"{format_duration(elapsed_hours - target_hours)} overdue",
            "elapsed_hours": round(elapsed_hours, 2),
            "progress_pct": 100,
            "age": format_age(created_at, now),
        }
    if ratio >= 0.75:
        return {
            "code": "at_risk",
            "label": "At risk",
            "detail": f"{format_duration(target_hours - elapsed_hours)} left",
            "elapsed_hours": round(elapsed_hours, 2),
            "progress_pct": min(99, int(round(ratio * 100))),
            "age": format_age(created_at, now),
        }
    return {
        "code": "on_track",
        "label": "On track",
        "detail": f"{format_duration(target_hours - elapsed_hours)} left",
        "elapsed_hours": round(elapsed_hours, 2),
        "progress_pct": max(4, int(round(ratio * 100))),
        "age": format_age(created_at, now),
    }


def attach_sla(rows):
    now = datetime.now(timezone.utc)
    for row in rows:
        row["sla"] = evaluate_sla(row, now=now)
    return rows
