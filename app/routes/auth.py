from urllib.parse import urlparse

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from psycopg.errors import UniqueViolation
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth_utils import home_url_for
from app.db import fetch_one, transaction

auth_bp = Blueprint("auth", __name__)


def _is_safe_next(target):
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/") and not target.startswith("//")


@auth_bp.route("/")
def index():
    if g.user is not None:
        return redirect(home_url_for(g.user["role"]))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(home_url_for(g.user["role"]))

    next_url = request.args.get("next", "")
    email = ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.form.get("next", "")

        if not email or not password:
            flash("Enter both your email address and password.", "error")
            return render_template("login.html", email=email, next_url=next_url), 400

        user = fetch_one(
            "SELECT user_id, full_name, email, password_hash, role FROM users WHERE LOWER(email) = %s",
            (email,),
        )
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email address or password.", "error")
            return render_template("login.html", email=email, next_url=next_url), 401

        session.clear()
        session.permanent = True
        session["user_id"] = user["user_id"]
        flash(f"Signed in as {user['full_name']}.", "success")

        if _is_safe_next(next_url):
            return redirect(next_url)
        return redirect(home_url_for(user["role"]))

    return render_template("login.html", email=email, next_url=next_url)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(home_url_for(g.user["role"]))

    full_name = ""
    email = ""

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        errors = []
        if len(full_name) < 2 or len(full_name) > 100:
            errors.append("Full name must be between 2 and 100 characters.")
        if "@" not in email or "." not in email.split("@")[-1] or len(email) > 150:
            errors.append("Enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm:
            errors.append("Password confirmation does not match.")

        if errors:
            for msg in errors:
                flash(msg, "error")
            return render_template("register.html", full_name=full_name, email=email), 400

        pw_hash = generate_password_hash(password, method="pbkdf2:sha256:260000")
        try:
            with transaction() as cur:
                cur.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, role)
                    VALUES (%s, %s, %s, 'customer')
                    RETURNING user_id, full_name, role
                    """,
                    (full_name, email, pw_hash),
                )
                created = cur.fetchone()
        except UniqueViolation:
            flash("An account with that email address already exists.", "error")
            return render_template("register.html", full_name=full_name, email=email), 409

        session.clear()
        session.permanent = True
        session["user_id"] = created["user_id"]
        flash(f"Welcome, {created['full_name']}. Your customer account is ready.", "success")
        return redirect(url_for("customer.my_tickets"))

    return render_template("register.html", full_name=full_name, email=email)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
