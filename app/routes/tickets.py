from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.auth_utils import login_required, role_required
from app.db import fetch_all, fetch_one, transaction
from app.sla import evaluate_sla

tickets_bp = Blueprint("tickets", __name__)

VALID_STATUSES = ("open", "in_progress", "resolved", "closed")


def _load_ticket(ticket_id):
    return fetch_one(
        """
        SELECT
            t.ticket_id,
            t.customer_id,
            t.agent_id,
            t.status,
            t.created_at,
            td.subject,
            td.description,
            td.category_id,
            td.priority_id,
            c.name AS category_name,
            c.is_active AS category_is_active,
            dp.name AS default_priority_name,
            p.name AS priority_name,
            p.severity_rank,
            p.sla_response_hours,
            p.sla_resolve_hours,
            cu.full_name AS customer_name,
            cu.email AS customer_email,
            au.full_name AS agent_name,
            au.email AS agent_email,
            a.department AS agent_department,
            r.resolution_id,
            r.summary AS resolution_summary,
            r.resolved_at,
            rau.full_name AS resolved_by_name,
            ra.department AS resolved_by_department
        FROM tickets t
        JOIN ticket_details td ON td.ticket_id = t.ticket_id
        JOIN users cu ON cu.user_id = t.customer_id
        JOIN categories c ON c.category_id = td.category_id
        JOIN priorities dp ON dp.priority_id = c.default_priority_id
        JOIN priorities p ON p.priority_id = td.priority_id
        LEFT JOIN agents a ON a.agent_id = t.agent_id
        LEFT JOIN users au ON au.user_id = a.user_id
        LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
        LEFT JOIN agents ra ON ra.agent_id = r.agent_id
        LEFT JOIN users rau ON rau.user_id = ra.user_id
        WHERE t.ticket_id = %s
        """,
        (ticket_id,),
    )


@tickets_bp.route("/tickets/<int:ticket_id>")
@login_required
def detail(ticket_id):
    ticket = _load_ticket(ticket_id)
    if ticket is None:
        abort(404)

    if g.user["role"] == "customer" and ticket["customer_id"] != g.user["user_id"]:
        abort(403)

    ticket["sla"] = evaluate_sla(ticket)

    agents = []
    if g.user["role"] in {"agent", "admin"}:
        agents = fetch_all(
            """
            SELECT
                a.agent_id,
                u.full_name,
                a.department,
                a.max_active_tickets,
                a.is_available,
                COUNT(t.ticket_id) FILTER (WHERE t.status IN ('open', 'in_progress')) AS active_count
            FROM agents a
            JOIN users u ON u.user_id = a.user_id
            LEFT JOIN tickets t ON t.agent_id = a.agent_id
            GROUP BY a.agent_id, u.full_name, a.department, a.max_active_tickets, a.is_available
            ORDER BY a.is_available DESC, u.full_name ASC
            """
        )

    return render_template(
        "ticket_detail.html",
        ticket=ticket,
        agents=agents,
        valid_statuses=VALID_STATUSES,
    )


@tickets_bp.route("/tickets/<int:ticket_id>/assign", methods=["POST"])
@role_required("agent", "admin")
def assign(ticket_id):
    ticket = fetch_one("SELECT ticket_id, status FROM tickets WHERE ticket_id = %s", (ticket_id,))
    if ticket is None:
        abort(404)

    agent_raw = request.form.get("agent_id", "").strip()
    next_view = request.form.get("return_to", "detail")

    if agent_raw == "":
        new_agent_id = None
        agent_label = "Unassigned"
    else:
        try:
            new_agent_id = int(agent_raw)
        except ValueError:
            flash("Invalid agent selection.", "error")
            return redirect(url_for("tickets.detail", ticket_id=ticket_id))

        agent_row = fetch_one(
            """
            SELECT a.agent_id, u.full_name
            FROM agents a
            JOIN users u ON u.user_id = a.user_id
            WHERE a.agent_id = %s
            """,
            (new_agent_id,),
        )
        if agent_row is None:
            flash("Selected agent does not exist.", "error")
            return redirect(url_for("tickets.detail", ticket_id=ticket_id))
        agent_label = agent_row["full_name"]

    with transaction() as cur:
        if new_agent_id is not None and ticket["status"] == "open":
            cur.execute(
                "UPDATE tickets SET agent_id = %s, status = 'in_progress' WHERE ticket_id = %s",
                (new_agent_id, ticket_id),
            )
        else:
            cur.execute(
                "UPDATE tickets SET agent_id = %s WHERE ticket_id = %s",
                (new_agent_id, ticket_id),
            )

    if new_agent_id is None:
        flash(f"Ticket #{ticket_id} returned to the unassigned queue.", "info")
    else:
        flash(f"Ticket #{ticket_id} assigned to {agent_label}.", "success")

    if next_view == "queue":
        return redirect(url_for("agent.queue"))
    return redirect(url_for("tickets.detail", ticket_id=ticket_id))


@tickets_bp.route("/tickets/<int:ticket_id>/status", methods=["POST"])
@role_required("agent", "admin")
def update_status(ticket_id):
    ticket = fetch_one("SELECT ticket_id, status FROM tickets WHERE ticket_id = %s", (ticket_id,))
    if ticket is None:
        abort(404)

    new_status = request.form.get("status", "").strip()
    if new_status not in VALID_STATUSES:
        flash("Invalid status value.", "error")
        return redirect(url_for("tickets.detail", ticket_id=ticket_id))

    if new_status == ticket["status"]:
        flash("Ticket already has that status.", "info")
        return redirect(url_for("tickets.detail", ticket_id=ticket_id))

    with transaction() as cur:
        cur.execute(
            "UPDATE tickets SET status = %s WHERE ticket_id = %s",
            (new_status, ticket_id),
        )

    label = new_status.replace("_", " ")
    flash(f"Ticket #{ticket_id} marked as {label}.", "success")
    return redirect(url_for("tickets.detail", ticket_id=ticket_id))


@tickets_bp.route("/tickets/<int:ticket_id>/resolve", methods=["POST"])
@role_required("agent", "admin")
def resolve(ticket_id):
    ticket = fetch_one(
        """
        SELECT t.ticket_id, t.agent_id, r.resolution_id
        FROM tickets t
        LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
        WHERE t.ticket_id = %s
        """,
        (ticket_id,),
    )
    if ticket is None:
        abort(404)

    summary = request.form.get("summary", "").strip()
    if len(summary) < 10:
        flash("Resolution summary must be at least 10 characters.", "error")
        return redirect(url_for("tickets.detail", ticket_id=ticket_id))

    if g.user["role"] == "agent":
        author_agent_id = g.user["agent_id"]
        if author_agent_id is None:
            flash("No agent profile is linked to your account.", "error")
            return redirect(url_for("tickets.detail", ticket_id=ticket_id))
    else:
        raw_agent = request.form.get("agent_id", "").strip()
        try:
            author_agent_id = int(raw_agent) if raw_agent else ticket["agent_id"]
        except ValueError:
            author_agent_id = None
        if author_agent_id is None:
            flash("Select the resolving agent for the resolution audit record.", "error")
            return redirect(url_for("tickets.detail", ticket_id=ticket_id))
        exists = fetch_one("SELECT agent_id FROM agents WHERE agent_id = %s", (author_agent_id,))
        if exists is None:
            flash("Selected resolving agent does not exist.", "error")
            return redirect(url_for("tickets.detail", ticket_id=ticket_id))

    with transaction() as cur:
        if ticket["resolution_id"] is None:
            cur.execute(
                """
                INSERT INTO resolutions (ticket_id, agent_id, summary)
                VALUES (%s, %s, %s)
                """,
                (ticket_id, author_agent_id, summary),
            )
            cur.execute(
                """
                UPDATE tickets
                SET status = 'resolved',
                    agent_id = COALESCE(agent_id, %s)
                WHERE ticket_id = %s
                """,
                (author_agent_id, ticket_id),
            )
            flash(f"Resolution recorded and ticket #{ticket_id} marked resolved.", "success")
        else:
            cur.execute(
                """
                UPDATE resolutions
                SET summary = %s,
                    agent_id = %s,
                    resolved_at = CURRENT_TIMESTAMP
                WHERE ticket_id = %s
                """,
                (summary, author_agent_id, ticket_id),
            )
            flash(f"Resolution updated for ticket #{ticket_id}.", "success")

    return redirect(url_for("tickets.detail", ticket_id=ticket_id))
