from functools import wraps

from flask import abort, g, redirect, request, session, url_for

from app.db import fetch_one

ROLE_HOME = {
    "customer": "customer.my_tickets",
    "agent": "agent.queue",
    "admin": "admin.overview",
}


def load_current_user():
    user_id = session.get("user_id")
    g.user = None
    if not user_id:
        return

    user = fetch_one(
        """
        SELECT
            u.user_id,
            u.full_name,
            u.email,
            u.role,
            a.agent_id,
            a.department,
            a.max_active_tickets,
            a.is_available
        FROM users u
        LEFT JOIN agents a ON a.user_id = u.user_id
        WHERE u.user_id = %s
        """,
        (user_id,),
    )
    if user is None:
        session.clear()
        return
    g.user = user


def home_url_for(role):
    endpoint = ROLE_HOME.get(role, "auth.login")
    return url_for(endpoint)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("auth.login", next=request.path))
            if g.user["role"] not in allowed_roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
