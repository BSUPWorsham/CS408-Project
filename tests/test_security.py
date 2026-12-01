"""Checkpoint 7 security check: route protection, CSRF, secrets from the environment, headers."""
import os
import re
import sqlite3

import pytest

from app import create_app, db, load_secret_key
from app.models import Intake
from manage_db import create_admin, upgrade

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# --- Route protections ---------------------------------------------------------

def protected_routes(app):
    """Every URL rule under /admin, discovered from the app itself.

    Because the list is built from app.url_map, any admin route added later is
    checked automatically, so a forgotten @login_required fails this test.
    """
    for rule in app.url_map.iter_rules():
        if rule.rule.startswith("/admin"):
            url = rule.rule.replace("<int:intake_id>", "1")
            for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
                yield method, url


def test_admin_routes_are_discovered(app):
    routes = set(protected_routes(app))
    assert ("GET", "/admin") in routes
    assert ("POST", "/admin/intakes/1/delete") in routes
    assert ("GET", "/admin/export.csv") in routes
    assert len(routes) >= 6


def test_every_admin_route_requires_login(app, client):
    db.session.add(Intake(client_name="Guarded", client_email="g@example.com", client_phone="2085550100",
                          age_category="60+", disability_details="x", tried_accommodations=False,
                          case_summary="x"))
    db.session.commit()

    for method, url in protected_routes(app):
        resp = client.open(url, method=method, data={"status": "Archived", "confirm": "yes"})
        assert resp.status_code == 302, (method, url)
        assert "/login" in resp.headers["Location"], (method, url)

    record = db.session.get(Intake, 1)
    assert record is not None and record.status == "New"  # nothing changed or deleted


def test_csv_export_requires_login(client):
    resp = client.get("/admin/export.csv")
    assert resp.status_code == 302
    assert b"Guarded" not in resp.data


# --- CSRF ------------------------------------------------------------------------

@pytest.fixture
def csrf_app(tmp_path):
    """The app with CSRF protection left ON, exactly as in production."""
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "csrf-test",
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "PDF_FOLDER": str(tmp_path / "pdfs"),
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.mark.parametrize("path, data", [
    ("/login", {"email": "a@b.com", "password": "x"}),
    ("/contact", {"name": "A", "email": "a@b.com", "message": "Hello there, testing."}),
    ("/intake", {"step": "1", "action": "next"}),
    ("/logout", {}),
])
def test_forms_reject_posts_without_csrf_token(csrf_app, path, data):
    resp = csrf_app.test_client().post(path, data=data)
    assert resp.status_code == 400


def test_forms_include_csrf_token(csrf_app):
    client = csrf_app.test_client()
    for path in ("/login", "/contact", "/intake"):
        assert b'name="csrf_token"' in client.get(path).data, path


# --- Secrets come from the environment ------------------------------------------

def test_secret_key_is_read_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "from-the-environment")
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:", "PDF_FOLDER": str(tmp_path)})
    assert app.config["SECRET_KEY"] == "from-the-environment"


def test_missing_secret_key_generates_a_random_persistent_one(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    first = load_secret_key(str(tmp_path))
    second = load_secret_key(str(tmp_path))
    assert first == second                        # same key across restarts and workers
    assert re.fullmatch(r"[0-9a-f]{64}", first)   # 256 random bits
    other = tmp_path / "other"
    other.mkdir()
    assert load_secret_key(str(other)) != first  # each install gets its own key
    if os.name == "posix":
        assert oct(os.stat(tmp_path / "secret_key").st_mode & 0o777) == "0o600"


def test_no_hard_coded_secrets_in_source():
    """No fallback secret key or default password may appear in the app code or scripts."""
    banned = ["dev-only-change-me", "choose-a-password", "SECRET_KEY=\"", "ADMIN_PASSWORD=\""]
    checked = 0
    for folder in ("app", "."):
        for name in os.listdir(os.path.join(ROOT, folder)):
            if name.endswith((".py", ".sh")) and not name.startswith("test_"):
                with open(os.path.join(ROOT, folder, name), encoding="utf-8") as f:
                    text = f.read()
                checked += 1
                for bad in banned:
                    assert bad not in text, f"{bad!r} found in {folder}/{name}"
    assert checked >= 8


def test_admin_account_comes_from_environment(tmp_path, monkeypatch):
    db_path = str(tmp_path / "aplin.db")
    upgrade(db_path)

    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    with pytest.raises(SystemExit):
        create_admin(db_path)

    monkeypatch.setenv("ADMIN_EMAIL", "Boss@AplinLaw.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "s3cret-from-env")
    assert create_admin(db_path) is True
    assert create_admin(db_path) is False  # running again never duplicates the account

    email, password_hash = sqlite3.connect(db_path).execute(
        "SELECT email, password_hash FROM Users").fetchone()
    assert email == "boss@aplinlaw.com"
    assert "s3cret-from-env" not in password_hash  # stored hashed, never in plain text


def test_secret_files_are_git_ignored():
    with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
        ignored = f.read()
    for pattern in ("*.pem", ".env", "instance/", "*.db"):
        assert pattern in ignored, pattern


# --- Response hardening -----------------------------------------------------------

def test_security_headers_on_every_page(client):
    for path in ("/", "/login", "/intake"):
        headers = client.get(path).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]


def test_private_pages_are_not_cached(client, login):
    login()
    assert client.get("/admin").headers["Cache-Control"] == "no-store"
    assert "no-store" not in client.get("/").headers.get("Cache-Control", "")


def test_pdfs_cannot_be_fetched_directly(app, client):
    real_pdf_dir = os.path.join(app.root_path, "static", "uploads", "pdfs")
    os.makedirs(real_pdf_dir, exist_ok=True)
    path = os.path.join(real_pdf_dir, "intake_99_secret.pdf")
    with open(path, "wb") as f:
        f.write(b"%PDF-1.4 private")
    try:
        assert client.get("/static/uploads/pdfs/intake_99_secret.pdf").status_code == 404
        assert client.get("/static/css/site.css").status_code == 200  # other static files still work
    finally:
        os.remove(path)


def test_session_cookie_is_http_only(app):
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"