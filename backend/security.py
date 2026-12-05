"""Session authentication, authorization policies and CSRF defense."""
from __future__ import annotations

import hmac
import secrets
from functools import wraps

from flask import abort, current_app, g, jsonify, redirect, request, session, url_for


def csrf_token() -> str:
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def init_request_security(app) -> None:
    @app.before_request
    def authorize_request():
        if request.endpoint is None:
            return None
        endpoint = request.endpoint
        if endpoint.startswith("static"):
            return None

        if session.get("user_id"):
            from backend.database import get_db

            user = get_db().execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
            if (user is None or not user["is_active"]
                    or int(session.get("auth_version", -1)) != user["session_version"]):
                session.clear()
                return redirect(url_for("auth.login"))
            g.current_user = user
        else:
            g.current_user = None

        is_login = endpoint == "auth.login"
        is_member_page = endpoint.startswith("members.")
        if not is_login and not is_member_page and g.current_user is None:
            if endpoint.startswith("api."):
                return jsonify(erreur="Authentification requise."), 401
            return redirect(url_for("auth.login", next=request.path))

        # Member pages are public GET-only views. They never accept writes, even
        # when the current browser also has an administrator session.
        if is_member_page:
            if request.method != "GET":
                abort(405)
            return None

        main_admin_only = {
            "web.download_database", "web.upload_database", "web.update_reported_2025_balance",
        }
        if endpoint in main_admin_only and not g.current_user["is_main_admin"]:
            abort(403)
        if endpoint == "web.upload_database":
            request.max_content_length = current_app.config["DATABASE_UPLOAD_MAX_BYTES"]

        if request.method == "POST":
            sent = request.form.get("csrf_token", "")
            expected = session.get("csrf_token", "")
            if not expected or not hmac.compare_digest(sent, expected):
                abort(400, description="Le formulaire a expiré. Veuillez actualiser la page.")

        if is_login:
            return None

        role = g.current_user["permission_level"]
        full_only = {
            "web.delete_subscription", "web.delete_bulk_subscriptions", "web.delete_expense",
        }
        write_allowed = {
            "web.add_subscription", "web.add_bulk_subscriptions", "web.edit_subscription",
            "web.expenses_page", "web.edit_expense",
        }
        if endpoint in full_only and role != "full":
            abort(403)
        if request.method == "POST" and endpoint in write_allowed and role not in {"write", "full"}:
            abort(403)
        if endpoint.startswith("users.") and role != "full":
            abort(403)
        if endpoint == "auth.update_main_credentials" and not g.current_user["is_main_admin"]:
            abort(403)
        if request.method == "POST" and endpoint not in write_allowed | full_only | {
            "auth.login", "auth.logout", "auth.update_main_credentials",
            "users.create_user", "users.update_user", "users.delete_user",
            "web.upload_database", "web.update_reported_2025_balance",
        }:
            abort(403)
        return None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not getattr(g, "current_user", None):
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped
