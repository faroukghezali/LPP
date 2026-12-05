"""Small authenticated JSON API for financial summaries."""
from flask import Blueprint, jsonify, request

from backend.services.finance import dashboard_data, period_from_query

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.get("/tableau-de-bord")
def dashboard_summary():
    month, year = period_from_query(request.args)
    data = dashboard_data(month, year)
    return jsonify({"devise": "DA", "mois": month, "periode": "tous_les_mois" if month == 0 else "mensuelle",
                    "annee": year, "recettes_de_la_periode_centimes": data["month_total"],
                    "recettes_mensuelles_centimes": data["month_total"] if month else None,
                    "recettes_annuelles_centimes": data["year_total"], "depenses_annuelles_centimes": data["year_expenses"],
                    "solde_ouverture_centimes": data["opening_balance_cents"],
                    "fonds_disponibles_centimes": data["available_balance_cents"],
                    "solde_annuel_centimes": data["closing_balance_cents"],
                    "appartements_payes": data["paid"], "appartements_en_attente": data["unpaid"]})
