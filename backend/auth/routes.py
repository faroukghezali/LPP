"""Administrator login and protected main-administrator settings."""
import re
import sqlite3
from urllib.parse import urlsplit

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from backend.database import get_db

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/connexion", methods=["GET", "POST"])
def login():
    if g.current_user:
        return redirect(url_for("web.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
        if user and user["is_active"] and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["auth_version"] = user["session_version"]
            session.permanent = True
            flash("Connexion réussie. Bienvenue.", "success")
            destination = request.args.get("next", "")
            if (not destination.startswith("/") or urlsplit(destination).netloc
                    or "\\" in destination):
                destination = url_for("web.dashboard")
            return redirect(destination)
        flash("Identifiants incorrects ou compte désactivé.", "error")
    no_accounts = get_db().execute("SELECT 1 FROM users LIMIT 1").fetchone() is None
    return render_template("auth.html", title="Connexion", eyebrow="ACCÈS SÉCURISÉ",
                           heading="Bienvenue.", description="Connectez-vous à votre espace d’administration.",
                           button="Se connecter", no_accounts=no_accounts)


@auth_bp.post("/deconnexion")
def logout():
    session.clear()
    flash("Vous êtes déconnecté(e).", "success")
    return redirect(url_for("auth.login"))


@auth_bp.post("/utilisateurs/identifiants-administrateur")
def update_main_credentials():
    user_id = g.current_user["id"]
    username = request.form.get("username", "").strip()
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", username):
        flash("Le nom d’utilisateur doit contenir 3 à 40 caractères autorisés.", "error")
    elif not check_password_hash(g.current_user["password_hash"], current_password):
        flash("Le mot de passe actuel est incorrect.", "error")
    elif new_password and len(new_password) < 12:
        flash("Le nouveau mot de passe doit contenir au moins 12 caractères.", "error")
    elif new_password != confirm_password:
        flash("La confirmation du nouveau mot de passe ne correspond pas.", "error")
    else:
        db = get_db()
        try:
            if new_password:
                db.execute("UPDATE users SET username=?,password_hash=?,session_version=session_version+1 WHERE id=? AND is_main_admin=1",
                           (username, generate_password_hash(new_password), user_id))
            else:
                db.execute("UPDATE users SET username=? WHERE id=? AND is_main_admin=1", (username, user_id))
            db.commit()
            session["username"] = username
            if new_password:
                session["auth_version"] = g.current_user["session_version"] + 1
            flash("Les identifiants de l’administrateur principal ont été mis à jour.", "success")
        except sqlite3.IntegrityError as error:
            db.rollback()
            if "UNIQUE" in str(error):
                flash("Ce nom d’utilisateur est déjà utilisé.", "error")
            else:
                raise
    return redirect(url_for("users.manage_users"))
