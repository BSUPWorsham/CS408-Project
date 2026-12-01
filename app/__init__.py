import os
import secrets

from flask import Flask, abort, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to view that page."
login_manager.login_message_category = "warning"

# Sent on every response. The site loads Bootstrap and fonts from CDNs, so the
# Content-Security-Policy allows those hosts and nothing else.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
        "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
}


def load_secret_key(instance_path):
    """Return the secret key that signs session cookies.

    Production reads SECRET_KEY from the environment (/etc/aplin-law.env via
    systemd). Without it, a random key is generated once and kept in
    app/instance/secret_key (git-ignored), so a fresh clone still runs safely.
    There is deliberately no hard-coded fallback: anyone who knew it could
    forge a staff login cookie.
    """
    key = os.environ.get("SECRET_KEY", "").strip()
    if key:
        return key

    path = os.path.join(instance_path, "secret_key")
    try:
        # O_EXCL: if two Gunicorn workers start at once, only one creates the file.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    for _ in range(50):  # the other worker may still be writing it
        with open(path) as f:
            key = f.read().strip()
        if key:
            return key
        import time
        time.sleep(0.05)
    raise RuntimeError(f"Could not read a secret key from {path}")


def create_app(test_config=None):
    base_dir = os.path.abspath(os.path.dirname(__file__))
    app = Flask(
        __name__,
        instance_path=os.path.join(base_dir, "instance"),  # matches configure.sh (app/instance)
    )
    app.config.update(
        SQLALCHEMY_DATABASE_URI="sqlite:///aplin.db",  # stored in app/instance/aplin.db
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        PDF_FOLDER=os.path.join(base_dir, "static", "uploads", "pdfs"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # Set SESSION_COOKIE_SECURE=1 in /etc/aplin-law.env once the site has HTTPS.
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        REMEMBER_COOKIE_HTTPONLY=True,
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["PDF_FOLDER"], exist_ok=True)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_secret_key(app.instance_path)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    @app.before_request
    def block_direct_pdf_access():
        # Client PDFs live under static/, but must only be served through the
        # checked routes (/intake/submitted/pdf and /admin/intakes/<id>/pdf).
        if request.path.startswith("/static/uploads/"):
            abort(404)

    @app.after_request
    def add_security_headers(response):
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.path.startswith(("/admin", "/intake", "/login")):
            response.headers["Cache-Control"] = "no-store"  # keep client data out of browser caches
        return response

    from app import models
    from app.public import public
    from app.auth import auth
    from app.admin import admin
    from app.intake import intake

    app.register_blueprint(public)
    app.register_blueprint(intake)
    app.register_blueprint(auth)
    app.register_blueprint(admin)

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(models.User, int(user_id))
        except (TypeError, ValueError):
            return None

    return app