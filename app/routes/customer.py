from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.auth_utils import role_required
from app.db import fetch_all, fetch_one, transaction
from app.sla import attach_sla

customer_bp = Blueprint("customer", __name__)

VALID_STATUSES = {"open", "in_progress", "resolved", "closed"}


@customer_bp.route("/tickets")
@role_required("customer")
def my_tickets():
    status_filter = request.args.get("status", "all").strip()
    if status_filter != "all" and status_filter not in VALID_STATUSES:
        status_filter = "all"

    conditions = ["t.customer_id = %s"]
    params = [g.user["user_id"]]

    if status_filter != "all":
        conditions.append("t.status = %s")
        params.append(status_filter)

    tickets = fetch_all(
        f"""
        SELECT
            t.ticket_id,
            t.status,
            t.created_at,
            td.subject,
            c.name AS category_name,
            p.name AS priority_name,
            p.severity_rank,
            p.sla_response_hours,
            p.sla_resolve_hours,
            au.full_name AS agent_name,
            r.resolved_at
        FROM tickets t
        JOIN ticket_details td ON td.ticket_id = t.ticket_id
        JOIN categories c ON c.category_id = td.category_id
        JOIN priorities p ON p.priority_id = td.priority_id
        LEFT JOIN agents a ON a.agent_id = t.agent_id
        LEFT JOIN users au ON au.user_id = a.user_id
        LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
        WHERE {' AND '.join(conditions)}
        ORDER BY t.created_at DESC
        """,
        tuple(params),
    )
    attach_sla(tickets)

    counts_row = fetch_one(
        """
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE status = 'open') AS open_count,
            COUNT(*) FILTER (WHERE status = 'in_progress') AS in_progress_count,
            COUNT(*) FILTER (WHERE status IN ('resolved', 'closed')) AS done_count
        FROM tickets
        WHERE customer_id = %s
        """,
        (g.user["user_id"],),
    )

    return render_template(
        "customer_tickets.html",
        tickets=tickets,
        counts=counts_row,
        status_filter=status_filter,
    )


@customer_bp.route("/tickets/new", methods=["GET", "POST"])
@role_required("customer")
def new_ticket():
    categories = fetch_all(
        """
        SELECT c.category_id, c.name, c.description, c.default_priority_id,
               p.name AS default_priority_name
        FROM categories c
        JOIN priorities p ON p.priority_id = c.default_priority_id
        WHERE c.is_active = TRUE
        ORDER BY c.name ASC
        """
    )
    priorities = fetch_all(
        """
        SELECT priority_id, name, severity_rank, sla_response_hours, sla_resolve_hours
        FROM priorities
        ORDER BY severity_rank ASC
        """
    )

    form_data = {"subject": "", "category_id": "", "priority_id": "", "description": ""}

    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        description = request.form.get("description", "").strip()
        category_raw = request.form.get("category_id", "").strip()
        priority_raw = request.form.get("priority_id", "").strip()

        form_data = {
            "subject": subject,
            "category_id": category_raw,
            "priority_id": priority_raw,
            "description": description,
        }

        valid_cat_ids = {c["category_id"] for c in categories}
        valid_pri_ids = {p["priority_id"] for p in priorities}

        errors = []
        if len(subject) < 4 or len(subject) > 150:
            errors.append("Subject must be between 4 and 150 characters.")
        if len(description) < 12:
            errors.append("Description must be at least 12 characters so an agent can investigate.")

        try:
            category_id = int(category_raw)
        except ValueError:
            category_id = None
        if category_id not in valid_cat_ids:
            errors.append("Select a valid active category.")

        try:
            priority_id = int(priority_raw)
        except ValueError:
            priority_id = None
        if priority_id not in valid_pri_ids:
            errors.append("Select a valid priority tier.")

        if errors:
            for msg in errors:
                flash(msg, "error")
            return (
                render_template(
                    "ticket_new.html",
                    categories=categories,
                    priorities=priorities,
                    form_data=form_data,
                ),
                400,
            )

        with transaction() as cur:
            cur.execute(
                """
                INSERT INTO tickets (customer_id, agent_id, status)
                VALUES (%s, NULL, 'open')
                RETURNING ticket_id
                """,
                (g.user["user_id"],),
            )
            ticket_id = cur.fetchone()["ticket_id"]

            cur.execute(
                """
                INSERT INTO ticket_details (ticket_id, category_id, priority_id, subject, description)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (ticket_id, category_id, priority_id, subject, description),
            )

        flash(f"Ticket #{ticket_id} submitted and added to the support queue.", "success")
        return redirect(url_for("tickets.detail", ticket_id=ticket_id))

    return render_template(
        "ticket_new.html",
        categories=categories,
        priorities=priorities,
        form_data=form_data,
    )
