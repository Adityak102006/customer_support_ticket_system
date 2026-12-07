from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.auth_utils import role_required
from app.db import fetch_all, fetch_one, transaction
from app.sla import attach_sla

agent_bp = Blueprint("agent", __name__, url_prefix="/agent")

VALID_SCOPES = {"all", "mine", "unassigned"}
VALID_STATUSES = {"active", "all", "open", "in_progress", "resolved", "closed"}


def _parse_optional_int(raw):
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


@agent_bp.route("/queue")
@role_required("agent", "admin")
def queue():
    scope = request.args.get("scope", "all").strip()
    if scope not in VALID_SCOPES:
        scope = "all"
    if scope == "mine" and g.user["agent_id"] is None:
        scope = "all"

    status = request.args.get("status", "active").strip()
    if status not in VALID_STATUSES:
        status = "active"

    priority_id = _parse_optional_int(request.args.get("priority_id", "").strip())
    category_id = _parse_optional_int(request.args.get("category_id", "").strip())
    search_q = request.args.get("q", "").strip()[:100]

    conditions = []
    params = []

    if scope == "mine" and g.user["agent_id"] is not None:
        conditions.append("t.agent_id = %s")
        params.append(g.user["agent_id"])
    elif scope == "unassigned":
        conditions.append("t.agent_id IS NULL")

    if status == "active":
        conditions.append("t.status IN ('open', 'in_progress')")
    elif status != "all":
        conditions.append("t.status = %s")
        params.append(status)

    if priority_id is not None:
        conditions.append("td.priority_id = %s")
        params.append(priority_id)

    if category_id is not None:
        conditions.append("td.category_id = %s")
        params.append(category_id)

    if search_q:
        conditions.append("(td.subject ILIKE %s OR cu.full_name ILIKE %s)")
        like_term = f"%{search_q}%"
        params.extend([like_term, like_term])

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    tickets = fetch_all(
        f"""
        SELECT
            t.ticket_id,
            t.agent_id,
            t.status,
            t.created_at,
            td.subject,
            cu.full_name AS customer_name,
            au.full_name AS agent_name,
            c.name AS category_name,
            p.name AS priority_name,
            p.severity_rank,
            p.sla_response_hours,
            p.sla_resolve_hours,
            r.resolved_at
        FROM tickets t
        JOIN ticket_details td ON td.ticket_id = t.ticket_id
        JOIN users cu ON cu.user_id = t.customer_id
        JOIN categories c ON c.category_id = td.category_id
        JOIN priorities p ON p.priority_id = td.priority_id
        LEFT JOIN agents a ON a.agent_id = t.agent_id
        LEFT JOIN users au ON au.user_id = a.user_id
        LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
        {where_clause}
        ORDER BY
            CASE WHEN t.status IN ('open', 'in_progress') THEN 0 ELSE 1 END,
            p.severity_rank DESC,
            t.created_at ASC
        """,
        tuple(params),
    )
    attach_sla(tickets)

    summary = fetch_one(
        """
        SELECT
            COUNT(*) FILTER (WHERE status IN ('open', 'in_progress')) AS active_total,
            COUNT(*) FILTER (WHERE status IN ('open', 'in_progress') AND agent_id IS NULL) AS unassigned_count,
            COUNT(*) FILTER (WHERE status IN ('open', 'in_progress') AND agent_id = %s) AS mine_count,
            COUNT(*) FILTER (WHERE status = 'resolved') AS resolved_count
        FROM tickets
        """,
        (g.user["agent_id"],),
    )

    priorities = fetch_all("SELECT priority_id, name FROM priorities ORDER BY severity_rank DESC")
    categories = fetch_all("SELECT category_id, name, is_active FROM categories ORDER BY name ASC")

    return render_template(
        "agent_queue.html",
        tickets=tickets,
        summary=summary,
        priorities=priorities,
        categories=categories,
        filters={
            "scope": scope,
            "status": status,
            "priority_id": priority_id,
            "category_id": category_id,
            "q": search_q,
        },
    )


@agent_bp.route("/availability", methods=["POST"])
@role_required("agent")
def toggle_availability():
    if g.user["agent_id"] is None:
        flash("No agent profile linked to your account.", "error")
        return redirect(url_for("agent.queue"))

    with transaction() as cur:
        cur.execute(
            """
            UPDATE agents
            SET is_available = NOT is_available
            WHERE agent_id = %s
            RETURNING is_available
            """,
            (g.user["agent_id"],),
        )
        updated = cur.fetchone()

    state = "available for assignment" if updated["is_available"] else "unavailable"
    flash(f"Your status is now {state}.", "info")
    return redirect(url_for("agent.queue"))
