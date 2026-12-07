from datetime import datetime
from time import perf_counter

from app.db import fetch_all, fetch_one, rolled_back_transaction

QUERY_CATALOG = [
    {
        "key": "create",
        "label": "CREATE",
        "category": "DDL · Rolled back",
        "is_write": True,
        "title": "Create temporary escalation log table with foreign key",
        "description": (
            "Creates a PostgreSQL table enforcing a primary key, foreign key to "
            "tickets(ticket_id) with ON DELETE CASCADE, and a CHECK constraint, then "
            "inspects information_schema.columns before rolling back."
        ),
        "sql": """CREATE TABLE sla_escalation_log (
    escalation_id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL
        REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    reason VARCHAR(120) NOT NULL
        CHECK (LENGTH(TRIM(reason)) > 0),
    escalated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = 'public' AND table_name = %s
ORDER BY ordinal_position;""",
    },
    {
        "key": "insert",
        "label": "INSERT",
        "category": "DML · Rolled back",
        "is_write": True,
        "title": "Insert a new ticket and its 1:1 ticket_details row atomically",
        "description": (
            "Demonstrates an atomic write across tickets and its identifying 1:1 child "
            "table ticket_details using parameterized placeholders and RETURNING, then "
            "rolls back the transaction so live row counts stay unchanged."
        ),
        "sql": """WITH new_ticket AS (
    INSERT INTO tickets (customer_id, agent_id, status)
    VALUES (%s, NULL, 'open')
    RETURNING ticket_id, customer_id, status, created_at
),
new_detail AS (
    INSERT INTO ticket_details (ticket_id, category_id, priority_id, subject, description)
    SELECT nt.ticket_id, %s, %s, %s, %s
    FROM new_ticket nt
    RETURNING ticket_id, category_id, priority_id, subject
)
SELECT nt.ticket_id, nt.customer_id, nt.status, nd.category_id, nd.priority_id, nd.subject, nt.created_at
FROM new_ticket nt
JOIN new_detail nd ON nd.ticket_id = nt.ticket_id;""",
    },
    {
        "key": "select",
        "label": "SELECT",
        "category": "DQL · Read-only",
        "is_write": False,
        "title": "Filter active tickets by minimum priority severity",
        "description": (
            "Parameterized read query returning open and in-progress tickets at or above "
            "the chosen severity rank, sorted by urgency first and oldest creation time."
        ),
        "sql": """SELECT
    t.ticket_id,
    td.subject,
    p.name AS priority,
    p.severity_rank,
    p.sla_resolve_hours,
    t.status,
    t.created_at
FROM tickets t
JOIN ticket_details td ON td.ticket_id = t.ticket_id
JOIN priorities p ON p.priority_id = td.priority_id
WHERE t.status IN ('open', 'in_progress')
  AND p.severity_rank >= %s
ORDER BY p.severity_rank DESC, t.created_at ASC;""",
    },
    {
        "key": "update",
        "label": "UPDATE",
        "category": "DML · Rolled back",
        "is_write": True,
        "title": "Assign an agent and move an open ticket to in_progress",
        "description": (
            "Updates tickets.agent_id and tickets.status for the selected ticket using "
            "parameterized bindings and returns the updated row before rolling back."
        ),
        "sql": """UPDATE tickets
SET agent_id = %s,
    status = 'in_progress'
WHERE ticket_id = %s
RETURNING ticket_id, customer_id, agent_id, status, created_at;""",
    },
    {
        "key": "delete",
        "label": "DELETE",
        "category": "DML · Rolled back",
        "is_write": True,
        "title": "Delete a ticket and verify ON DELETE CASCADE cleanup",
        "description": (
            "Removes one ticket inside a transaction to confirm PostgreSQL automatically "
            "cascades deletion to its identifying ticket_details row and any linked "
            "resolutions row, then rolls back cleanly."
        ),
        "sql": """DELETE FROM tickets
WHERE ticket_id = %s
RETURNING ticket_id, customer_id, agent_id, status;""",
    },
    {
        "key": "join",
        "label": "JOIN",
        "category": "DQL · Read-only",
        "is_write": False,
        "title": "Join all 7 tables (INNER + LEFT JOIN) or inspect customer optionality",
        "description": (
            "Connects tickets, ticket_details, users (customer and agent), agents, "
            "categories, priorities, and resolutions in one query, preserving unassigned "
            "tickets and unresolved tickets via LEFT JOIN."
        ),
        "sql": """SELECT
    t.ticket_id,
    td.subject,
    cu.full_name AS customer,
    COALESCE(au.full_name, 'Unassigned') AS agent,
    c.name AS category,
    p.name AS priority,
    t.status,
    CASE WHEN r.resolution_id IS NOT NULL THEN 'Resolved' ELSE 'Pending' END AS resolution
FROM tickets t
JOIN ticket_details td ON td.ticket_id = t.ticket_id
JOIN users cu ON cu.user_id = t.customer_id
JOIN categories c ON c.category_id = td.category_id
JOIN priorities p ON p.priority_id = td.priority_id
LEFT JOIN agents a ON a.agent_id = t.agent_id
LEFT JOIN users au ON au.user_id = a.user_id
LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
ORDER BY p.severity_rank DESC, t.ticket_id ASC;""",
    },
]

JOIN_CUSTOMER_SQL = """SELECT
    u.user_id,
    u.full_name AS customer,
    u.email,
    COUNT(t.ticket_id) AS total_tickets,
    COUNT(r.resolution_id) AS resolved_tickets
FROM users u
LEFT JOIN tickets t ON t.customer_id = u.user_id
LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
WHERE u.role = %s
GROUP BY u.user_id, u.full_name, u.email
ORDER BY total_tickets DESC, u.full_name ASC;"""

CATALOG_BY_KEY = {item["key"]: item for item in QUERY_CATALOG}


def _serialize_value(val):
    if val is None:
        return "NULL"
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M UTC")
    return str(val)


def _format_rows(rows):
    if not rows:
        return [], []
    columns = list(rows[0].keys())
    formatted = [[_serialize_value(row[col]) for col in columns] for row in rows]
    return columns, formatted


def get_query_options():
    tickets = fetch_all(
        """
        SELECT t.ticket_id, td.subject, t.status,
               (r.resolution_id IS NOT NULL) AS has_resolution
        FROM tickets t
        JOIN ticket_details td ON td.ticket_id = t.ticket_id
        LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
        ORDER BY t.ticket_id ASC
        """
    )
    agents = fetch_all(
        """
        SELECT a.agent_id, u.full_name, a.department, a.is_available
        FROM agents a
        JOIN users u ON u.user_id = a.user_id
        ORDER BY a.agent_id ASC
        """
    )
    return {"tickets": tickets, "agents": agents}


def _safe_int(value, fallback, valid_set=None):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return fallback
    if valid_set is not None and parsed not in valid_set:
        return fallback
    return parsed


def execute_predefined_query(key, params=None):
    if key not in CATALOG_BY_KEY:
        raise ValueError(f"Unknown predefined query key: {key}")

    params = params or {}
    meta = CATALOG_BY_KEY[key]
    sql_display = meta["sql"]
    start = perf_counter()

    if key == "select":
        min_sev = _safe_int(params.get("min_severity"), 2, {1, 2, 3, 4})
        rows = fetch_all(meta["sql"], (min_sev,))
        elapsed_ms = round((perf_counter() - start) * 1000, 2)
        cols, body = _format_rows(rows)
        return {
            "key": key,
            "sql": sql_display,
            "bound_params": [f"min_severity = {min_sev}"],
            "columns": cols,
            "rows": body,
            "row_count": len(body),
            "elapsed_ms": elapsed_ms,
            "rolled_back": False,
            "verification": f"Read-only query executed against live PostgreSQL data ({len(body)} rows).",
        }

    if key == "join":
        mode = params.get("join_mode", "all_tickets")
        if mode == "customer_summary":
            sql_display = JOIN_CUSTOMER_SQL
            rows = fetch_all(JOIN_CUSTOMER_SQL, ("customer",))
            bound = ["role = 'customer'"]
            note = "LEFT JOIN preserves customers with 0 tickets (optional 0..N participation)."
        else:
            rows = fetch_all(meta["sql"])
            bound = ["(none)"]
            note = "Combines all 7 tables across INNER JOIN and LEFT JOIN relationships."
        elapsed_ms = round((perf_counter() - start) * 1000, 2)
        cols, body = _format_rows(rows)
        return {
            "key": key,
            "sql": sql_display,
            "bound_params": bound,
            "columns": cols,
            "rows": body,
            "row_count": len(body),
            "elapsed_ms": elapsed_ms,
            "rolled_back": False,
            "verification": note,
        }

    if key == "create":
        with rolled_back_transaction() as cur:
            cur.execute(
                """
                CREATE TABLE sla_escalation_log (
                    escalation_id SERIAL PRIMARY KEY,
                    ticket_id INTEGER NOT NULL
                        REFERENCES tickets(ticket_id) ON DELETE CASCADE,
                    reason VARCHAR(120) NOT NULL
                        CHECK (LENGTH(TRIM(reason)) > 0),
                    escalated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute(
                """
                SELECT column_name, data_type, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = %s
                ORDER BY ordinal_position
                """,
                ("sla_escalation_log",),
            )
            rows = cur.fetchall()
        check = fetch_one("SELECT to_regclass('public.sla_escalation_log') AS exists_after")
        elapsed_ms = round((perf_counter() - start) * 1000, 2)
        cols, body = _format_rows(rows)
        verified_gone = check["exists_after"] is None
        return {
            "key": key,
            "sql": sql_display,
            "bound_params": ["table_name = 'sla_escalation_log'"],
            "columns": cols,
            "rows": body,
            "row_count": len(body),
            "elapsed_ms": elapsed_ms,
            "rolled_back": True,
            "verification": (
                "Transaction rolled back. Verified public.sla_escalation_log is absent after rollback."
                if verified_gone
                else "Warning: temporary table still present."
            ),
        }

    if key == "insert":
        before = fetch_one("SELECT COUNT(*) AS cnt FROM tickets")["cnt"]
        customer = fetch_one("SELECT user_id FROM users WHERE role = 'customer' ORDER BY user_id ASC LIMIT 1")
        category = fetch_one("SELECT category_id, default_priority_id FROM categories WHERE is_active = TRUE ORDER BY category_id ASC LIMIT 1")
        if not customer or not category:
            raise ValueError("Seed data is required to run the INSERT demonstration.")

        bind = (
            customer["user_id"],
            category["category_id"],
            category["default_priority_id"],
            "Preview ticket created inside rolled-back transaction",
            "Demonstrates atomic 1:1 insert into tickets and ticket_details without mutating live data.",
        )
        with rolled_back_transaction() as cur:
            cur.execute(meta["sql"], bind)
            rows = cur.fetchall()
            # Keep sequence tidy isn't required for correctness, rollback reverts rows cleanly.
        after = fetch_one("SELECT COUNT(*) AS cnt FROM tickets")["cnt"]
        elapsed_ms = round((perf_counter() - start) * 1000, 2)
        cols, body = _format_rows(rows)
        return {
            "key": key,
            "sql": sql_display,
            "bound_params": [
                f"customer_id = {bind[0]}",
                f"category_id = {bind[1]}",
                f"priority_id = {bind[2]}",
                "subject = 'Preview ticket created inside rolled-back transaction'",
            ],
            "columns": cols,
            "rows": body,
            "row_count": len(body),
            "elapsed_ms": elapsed_ms,
            "rolled_back": True,
            "verification": f"Transaction rolled back. tickets row count before: {before}, after: {after}.",
        }

    if key == "update":
        valid_tickets = {r["ticket_id"] for r in fetch_all("SELECT ticket_id FROM tickets")}
        valid_agents = {r["agent_id"] for r in fetch_all("SELECT agent_id FROM agents")}
        default_ticket = min(valid_tickets) if valid_tickets else 1
        default_agent = min(valid_agents) if valid_agents else 1
        ticket_id = _safe_int(params.get("ticket_id"), default_ticket, valid_tickets)
        agent_id = _safe_int(params.get("agent_id"), default_agent, valid_agents)

        before_row = fetch_one(
            "SELECT ticket_id, agent_id, status FROM tickets WHERE ticket_id = %s",
            (ticket_id,),
        )
        with rolled_back_transaction() as cur:
            cur.execute(meta["sql"], (agent_id, ticket_id))
            rows = cur.fetchall()
        after_row = fetch_one(
            "SELECT ticket_id, agent_id, status FROM tickets WHERE ticket_id = %s",
            (ticket_id,),
        )
        elapsed_ms = round((perf_counter() - start) * 1000, 2)
        cols, body = _format_rows(rows)
        return {
            "key": key,
            "sql": sql_display,
            "bound_params": [f"agent_id = {agent_id}", f"ticket_id = {ticket_id}"],
            "columns": cols,
            "rows": body,
            "row_count": len(body),
            "elapsed_ms": elapsed_ms,
            "rolled_back": True,
            "verification": (
                f"Transaction rolled back. Ticket #{ticket_id} status stayed '{after_row['status']}' "
                f"(agent_id={after_row['agent_id'] or 'NULL'}, matched prior '{before_row['status']}')."
            ),
        }

    if key == "delete":
        valid_tickets = {r["ticket_id"] for r in fetch_all("SELECT ticket_id FROM tickets")}
        resolved_sample = fetch_one("SELECT ticket_id FROM resolutions ORDER BY ticket_id ASC LIMIT 1")
        fallback_tid = resolved_sample["ticket_id"] if resolved_sample else (min(valid_tickets) if valid_tickets else 1)
        ticket_id = _safe_int(params.get("delete_ticket_id"), fallback_tid, valid_tickets)

        counts_before = fetch_one(
            """
            SELECT
                (SELECT COUNT(*) FROM tickets) AS tickets,
                (SELECT COUNT(*) FROM ticket_details) AS details,
                (SELECT COUNT(*) FROM resolutions) AS resolutions
            """
        )
        with rolled_back_transaction() as cur:
            cur.execute(meta["sql"], (ticket_id,))
            rows = cur.fetchall()
            cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM tickets) AS tickets,
                    (SELECT COUNT(*) FROM ticket_details) AS details,
                    (SELECT COUNT(*) FROM resolutions) AS resolutions
                """
            )
            counts_inside = cur.fetchone()
        counts_after = fetch_one(
            """
            SELECT
                (SELECT COUNT(*) FROM tickets) AS tickets,
                (SELECT COUNT(*) FROM ticket_details) AS details,
                (SELECT COUNT(*) FROM resolutions) AS resolutions
            """
        )
        elapsed_ms = round((perf_counter() - start) * 1000, 2)
        cols, body = _format_rows(rows)
        cascaded_details = counts_before["details"] - counts_inside["details"]
        cascaded_res = counts_before["resolutions"] - counts_inside["resolutions"]
        return {
            "key": key,
            "sql": sql_display,
            "bound_params": [f"ticket_id = {ticket_id}"],
            "columns": cols,
            "rows": body,
            "row_count": len(body),
            "elapsed_ms": elapsed_ms,
            "rolled_back": True,
            "verification": (
                f"Inside transaction: deleted 1 ticket, cascaded {cascaded_details} ticket_details "
                f"and {cascaded_res} resolutions. Rolled back — counts intact "
                f"({counts_after['tickets']}/{counts_after['details']}/{counts_after['resolutions']})."
            ),
        }

    raise ValueError(f"Unhandled query key: {key}")
