from flask import Blueprint, render_template

from app.auth_utils import role_required
from app.db import fetch_all
from app.sla import attach_sla, format_duration

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/overview")
@role_required("admin")
def overview():
    all_tickets = fetch_all(
        """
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
        ORDER BY p.severity_rank DESC, t.created_at ASC
        """
    )
    attach_sla(all_tickets)

    total_tickets = len(all_tickets)
    status_counts = {"open": 0, "in_progress": 0, "resolved": 0, "closed": 0}
    sla_counts = {"met": 0, "on_track": 0, "at_risk": 0, "breached": 0}
    unassigned_active = 0
    watchlist = []

    for ticket in all_tickets:
        status_counts[ticket["status"]] += 1
        sla_counts[ticket["sla"]["code"]] += 1
        if ticket["status"] in {"open", "in_progress"}:
            if ticket["agent_id"] is None:
                unassigned_active += 1
            if ticket["sla"]["code"] in {"breached", "at_risk"}:
                watchlist.append(ticket)

    resolved_count = sum(1 for t in all_tickets if t["resolved_at"] is not None)
    resolved_on_time = sum(
        1 for t in all_tickets if t["resolved_at"] is not None and t["sla"]["code"] == "met"
    )
    sla_compliance_pct = (
        int(round((resolved_on_time / resolved_count) * 100)) if resolved_count else 100
    )

    sla_bars = []
    for code, label in [
        ("met", "SLA met"),
        ("on_track", "On track"),
        ("at_risk", "At risk"),
        ("breached", "Breached"),
    ]:
        cnt = sla_counts[code]
        pct = round((cnt / total_tickets) * 100, 1) if total_tickets else 0
        sla_bars.append({"code": code, "label": label, "count": cnt, "pct": pct})

    agents = fetch_all(
        """
        WITH active_load AS (
            SELECT agent_id, COUNT(*) AS active_tickets
            FROM tickets
            WHERE status IN ('open', 'in_progress') AND agent_id IS NOT NULL
            GROUP BY agent_id
        ),
        resolution_stats AS (
            SELECT
                r.agent_id,
                COUNT(*) AS resolved_tickets,
                AVG(EXTRACT(EPOCH FROM (r.resolved_at - t.created_at)) / 3600.0) AS avg_resolve_hours
            FROM resolutions r
            JOIN tickets t ON t.ticket_id = r.ticket_id
            GROUP BY r.agent_id
        )
        SELECT
            a.agent_id,
            u.full_name,
            u.email,
            a.department,
            a.max_active_tickets,
            a.is_available,
            COALESCE(al.active_tickets, 0) AS active_tickets,
            COALESCE(rs.resolved_tickets, 0) AS resolved_tickets,
            rs.avg_resolve_hours
        FROM agents a
        JOIN users u ON u.user_id = a.user_id
        LEFT JOIN active_load al ON al.agent_id = a.agent_id
        LEFT JOIN resolution_stats rs ON rs.agent_id = a.agent_id
        ORDER BY a.is_available DESC, active_tickets DESC, u.full_name ASC
        """
    )
    for agent in agents:
        cap = agent["max_active_tickets"]
        agent["load_pct"] = min(100, int(round((agent["active_tickets"] / cap) * 100))) if cap else 0
        avg_h = agent["avg_resolve_hours"]
        agent["avg_resolve_label"] = format_duration(float(avg_h)) if avg_h is not None else "—"

    by_priority = fetch_all(
        """
        SELECT
            p.name,
            p.severity_rank,
            p.sla_response_hours,
            p.sla_resolve_hours,
            COUNT(td.ticket_id) AS total,
            COUNT(td.ticket_id) FILTER (WHERE t.status IN ('open', 'in_progress')) AS active
        FROM priorities p
        LEFT JOIN ticket_details td ON td.priority_id = p.priority_id
        LEFT JOIN tickets t ON t.ticket_id = td.ticket_id
        GROUP BY p.priority_id, p.name, p.severity_rank, p.sla_response_hours, p.sla_resolve_hours
        ORDER BY p.severity_rank DESC
        """
    )

    by_category = fetch_all(
        """
        SELECT
            c.name,
            c.is_active,
            dp.name AS default_priority,
            COUNT(td.ticket_id) AS total,
            COUNT(td.ticket_id) FILTER (WHERE t.status IN ('open', 'in_progress')) AS active
        FROM categories c
        JOIN priorities dp ON dp.priority_id = c.default_priority_id
        LEFT JOIN ticket_details td ON td.category_id = c.category_id
        LEFT JOIN tickets t ON t.ticket_id = td.ticket_id
        GROUP BY c.category_id, c.name, c.is_active, dp.name
        ORDER BY total DESC, c.name ASC
        """
    )

    table_counts = fetch_all(
        """
        SELECT 'users' AS table_name, COUNT(*) AS row_count FROM users
        UNION ALL SELECT 'agents', COUNT(*) FROM agents
        UNION ALL SELECT 'priorities', COUNT(*) FROM priorities
        UNION ALL SELECT 'categories', COUNT(*) FROM categories
        UNION ALL SELECT 'tickets', COUNT(*) FROM tickets
        UNION ALL SELECT 'ticket_details', COUNT(*) FROM ticket_details
        UNION ALL SELECT 'resolutions', COUNT(*) FROM resolutions
        ORDER BY table_name
        """
    )

    watchlist.sort(key=lambda t: (0 if t["sla"]["code"] == "breached" else 1, -t["severity_rank"]))

    return render_template(
        "admin_overview.html",
        total_tickets=total_tickets,
        status_counts=status_counts,
        unassigned_active=unassigned_active,
        sla_compliance_pct=sla_compliance_pct,
        resolved_on_time=resolved_on_time,
        resolved_count=resolved_count,
        sla_counts=sla_counts,
        sla_bars=sla_bars,
        agents=agents,
        by_priority=by_priority,
        by_category=by_category,
        watchlist=watchlist,
        table_counts=table_counts,
    )
