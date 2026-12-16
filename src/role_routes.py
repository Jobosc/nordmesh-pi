"""API routes for choosing whether this device is a Meshnet host or client."""

from flask import Blueprint, jsonify, request

import role

blueprint = Blueprint("role", __name__)


@blueprint.route("/api/role")
def api_get_role():
    return jsonify({"role": role.get_role(), "roles": list(role.ROLES)})


@blueprint.route("/api/role", methods=["POST"])
def api_set_role():
    data = request.get_json(force=True, silent=True) or {}
    chosen = str(data.get("role", "")).strip().lower()
    try:
        role.set_role(chosen)
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except OSError as exc:
        return jsonify({"success": False, "message": f"Could not save the role: {exc}"}), 500
    return jsonify({"success": True, "role": chosen, "message": f"This device is now a Meshnet {chosen}."})
