from flask import Flask, g, render_template, request
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from app.auth_utils import load_current_user
from app.config import Config
from app.db import init_db

csrf = CSRFProtect()


def create_app():
    Config.validate()

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    csrf.init_app(app)
    init_db(app)

    @app.before_request
    def _load_user():
        load_current_user()

    @app.context_processor
    def _inject_globals():
        return {"current_user": getattr(g, "user", None)}

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    from app.routes.admin import admin_bp
    from app.routes.agent import agent_bp
    from app.routes.auth import auth_bp
    from app.routes.customer import customer_bp
    from app.routes.reference import reference_bp
    from app.routes.tickets import tickets_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(tickets_bp)
    app.register_blueprint(agent_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(reference_bp)

    @app.errorhandler(403)
    def forbidden(_err):
        return (
            render_template(
                "error.html",
                code=403,
                title="Access restricted",
                message="Your account role does not have permission to open this page.",
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(_err):
        return (
            render_template(
                "error.html",
                code=404,
                title="Page not found",
                message="The ticket or page you requested does not exist.",
            ),
            404,
        )

    @app.errorhandler(CSRFError)
    def handle_csrf(err):
        cookie_name = app.config.get("SESSION_COOKIE_NAME", "session")
        has_session_cookie = cookie_name in request.cookies
        app.logger.warning(
            "CSRF rejected %s %s: %s (session_cookie=%s)",
            request.method,
            request.path,
            err.description,
            has_session_cookie,
        )
        if not has_session_cookie:
            message = (
                "Your browser did not send a session cookie with this request. "
                "Enable cookies for this site, open the app in its own browser tab, "
                "refresh, and submit again."
            )
        else:
            message = (
                "The security token for this form was missing or expired. "
                "Go back, refresh the page, and submit again."
            )
        return (
            render_template(
                "error.html",
                code=400,
                title="Session token expired",
                message=message,
            ),
            400,
        )

    @app.errorhandler(500)
    def server_error(_err):
        return (
            render_template(
                "error.html",
                code=500,
                title="Unexpected server error",
                message="Something went wrong while processing your request. Please try again shortly.",
            ),
            500,
        )

    return app
