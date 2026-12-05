"""Application factory and shared Flask configuration."""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from datetime import timedelta

from flask import Flask, render_template, session

from backend.database import close_db, init_db


def _local_session_key(project_root: Path) -> str:
    """Load or create a persistent random key for local application runs."""
    key_file = project_root / ".instance" / "session_key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        key = key_file.read_text(encoding="ascii").strip()
        if key:
            return key
    except FileNotFoundError:
        pass

    key = secrets.token_hex(32)
    try:
        with key_file.open("x", encoding="ascii") as stream:
            stream.write(key)
    except FileExistsError:
        existing_key = key_file.read_text(encoding="ascii").strip()
        if existing_key:
            return existing_key
        key_file.write_text(key, encoding="ascii")
    return key


def create_app(test_config: dict | None = None) -> Flask:
    project_root = Path(__file__).resolve().parent.parent
    supplied_config = test_config or {}
    session_key = (supplied_config.get("SECRET_KEY") or os.environ.get("FLASK_SECRET_KEY")
                   or _local_session_key(project_root))
    app = Flask(
        __name__,
        template_folder=str(project_root / "frontend" / "templates"),
        static_folder=str(project_root / "frontend" / "static"),
        static_url_path="/assets",
    )
    app.config.from_mapping(
        SECRET_KEY=session_key,
        DATABASE=os.environ.get("BUILDING_DB", str(project_root / "building.db")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=1 * 1024 * 1024,
        DATABASE_UPLOAD_MAX_BYTES=64 * 1024 * 1024,
        TEMPLATES_AUTO_RELOAD=True,
    )
    if test_config:
        app.config.update(test_config)
    app.jinja_env.globals["enumerate"] = enumerate

    app.teardown_appcontext(close_db)
    init_db(app)
    from backend.security import init_request_security
    init_request_security(app)

    from backend.auth.routes import auth_bp
    from backend.routes import web_bp
    from backend.api.routes import api_bp
    from backend.users import users_bp
    from backend.member_routes import members_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(members_bp)

    @app.context_processor
    def shared_template_values():
        from datetime import date
        from backend.security import csrf_token

        from flask import g
        return {"today": date.today().isoformat(), "csrf_token": csrf_token,
                "current_user": getattr(g, "current_user", None)}

    @app.template_filter("money")
    def format_money(cents: int | None) -> str:
        return f"{(cents or 0) / 100:,.2f}".replace(",", "\u202f").replace(".", ",")

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(500)
    def french_error(error):
        messages = {400: "La demande n’a pas pu être validée. Actualisez la page et réessayez.",
                    403: "Vous n’êtes pas autorisé(e) à effectuer cette action.",
                    404: "La page demandée est introuvable.",
                    500: "Une erreur est survenue. Réessayez dans quelques instants."}
        return render_template("error.html", status=error.code, message=messages.get(error.code, messages[500])), error.code

    return app
