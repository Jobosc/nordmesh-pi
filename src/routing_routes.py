"""API routes for the client-side Meshnet features in routing.py."""

from flask import Blueprint, jsonify, request

import routing

blueprint = Blueprint("routing", __name__)


@blueprint.route("/api/routing")
def api_routing_status():
    return jsonify(routing.routing_status())


@blueprint.route("/api/peers/<path:peer>/connect", methods=["POST"])
def api_connect_to_peer(peer):
    ok, msg = routing.connect_to_peer(peer)
    return jsonify({"success": ok, "message": msg})


@blueprint.route("/api/routing/disconnect", methods=["POST"])
def api_disconnect():
    ok, msg = routing.disconnect()
    return jsonify({"success": ok, "message": msg})


@blueprint.route("/api/device/nickname", methods=["POST"])
def api_set_device_nickname():
    data = request.get_json(force=True, silent=True) or {}
    nickname = str(data.get("nickname") or "").strip()
    ok, msg = routing.set_device_nickname(nickname)
    return jsonify({"success": ok, "message": msg})
