from pathlib import Path

from flask import Blueprint, abort, render_template, request, send_from_directory

from app.db import fetch_all
from app.queries import (
    CATALOG_BY_KEY,
    QUERY_CATALOG,
    execute_predefined_query,
    get_query_options,
)

reference_bp = Blueprint("reference", __name__)

DIAGRAMS_DIR = Path(__file__).resolve().parents[2] / "diagrams"

ALLOWED_DIAGRAM_FILES = {
    "logical_er_diagram.svg": "image/svg+xml",
    "logical_er_diagram.png": "image/png",
    "logical_er_diagram.pdf": "application/pdf",
    "physical_schema_diagram.svg": "image/svg+xml",
    "physical_schema_diagram.png": "image/png",
    "physical_schema_diagram.pdf": "application/pdf",
}

SCHEMA_SUMMARY = [
    ("users", "user_id", "—", "Authentication, credentials, and roles (customer, agent, admin)"),
    ("agents", "agent_id", "user_id -> users (CASCADE)", "1:1 staff profile with department, cap, availability"),
    ("priorities", "priority_id", "—", "Severity rank (1–5) and SLA response/resolution hours"),
    ("categories", "category_id", "default_priority_id -> priorities (RESTRICT)", "Issue classification catalog with soft-retire flag"),
    ("tickets", "ticket_id", "customer_id -> users (RESTRICT), agent_id -> agents (SET NULL)", "Core routing header, status, and SLA clock start"),
    ("ticket_details", "ticket_id", "ticket_id -> tickets (CASCADE), category_id & priority_id (RESTRICT)", "Identifying 1:1 payload holding subject and description"),
    ("resolutions", "resolution_id", "ticket_id -> tickets (CASCADE), agent_id -> agents (RESTRICT)", "Optional 1:1 closure summary authored by an agent"),
]


@reference_bp.route("/diagrams")
def diagrams():
    active_model = request.args.get("model", "logical").strip().lower()
    if active_model not in {"logical", "physical"}:
        active_model = "logical"
    return render_template(
        "diagrams.html",
        active_model=active_model,
        schema_summary=SCHEMA_SUMMARY,
    )


@reference_bp.route("/diagrams/file/<filename>")
def diagram_file(filename):
    mimetype = ALLOWED_DIAGRAM_FILES.get(filename)
    if mimetype is None:
        abort(404)
    as_download = request.args.get("download") == "1"
    return send_from_directory(
        DIAGRAMS_DIR,
        filename,
        mimetype=mimetype,
        as_attachment=as_download,
    )


@reference_bp.route("/sql-queries", methods=["GET", "POST"])
def sql_queries():
    selected_key = (
        request.form.get("query_key")
        if request.method == "POST"
        else request.args.get("type", "select")
    )
    selected_key = (selected_key or "select").strip().lower()
    if selected_key not in CATALOG_BY_KEY:
        selected_key = "select"

    selected_meta = CATALOG_BY_KEY[selected_key]
    options = get_query_options()
    form_params = {
        "min_severity": request.values.get("min_severity", "2"),
        "join_mode": request.values.get("join_mode", "all_tickets"),
        "ticket_id": request.values.get("ticket_id", "1"),
        "agent_id": request.values.get("agent_id", "3"),
        "delete_ticket_id": request.values.get("delete_ticket_id", "10"),
    }

    result = None
    batch_results = None

    if request.method == "POST":
        if request.form.get("run_all") == "1":
            batch_results = [execute_predefined_query(item["key"], form_params) for item in QUERY_CATALOG]
            result = next((r for r in batch_results if r["key"] == selected_key), None)
        else:
            result = execute_predefined_query(selected_key, form_params)
    elif not selected_meta["is_write"]:
        result = execute_predefined_query(selected_key, form_params)

    live_counts = fetch_all(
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

    return render_template(
        "sql_queries.html",
        catalog=QUERY_CATALOG,
        selected=selected_meta,
        result=result,
        batch_results=batch_results,
        options=options,
        form_params=form_params,
        live_counts=live_counts,
    )
