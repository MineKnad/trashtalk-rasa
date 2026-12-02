import json
import logging
import os
from uuid import UUID

import requests
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from requests.exceptions import RequestException

from actions.waste_lookup import format_lookup_result, lookup_disposal
from actions.waste_models import WasteRule
from actions.waste_repository import KnowledgeBaseError, load_knowledge

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__, static_folder="frontend")

CORS(app, resources={r"/*": {"origins": "*"}})

# Default Rasa server URL
DEFAULT_RASA_URL = "http://localhost:5005/webhooks/rest/webhook"


# Serve frontend files
@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_static(path):
    if path and os.path.exists(os.path.join(app.static_folder, path)):
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/check_rasa", methods=["GET"])
def check_rasa():
    rasa_url = os.environ.get("RASA_URL", "http://localhost:5005")
    try:
        # Try to connect to the server's health endpoint
        response = requests.get(f"{rasa_url}/version", timeout=3)
        if response.ok:
            return jsonify({"status": "available", "version": response.json()})
        else:
            return jsonify(
                {"status": "unavailable", "reason": "API responded with error"}
            ), 503
    except RequestException as e:
        logger.error(f"Failed to connect to Rasa server: {e!s}")
        return jsonify({"status": "unavailable", "reason": str(e)}), 503


def validate_session_id(value: object) -> str | None:
    """Validate and normalize a random UUIDv4 session identifier."""
    if not isinstance(value, str):
        return None

    try:
        session_id = UUID(value)
    except ValueError:
        return None

    if session_id.version != 4:
        return None

    return str(session_id)


# Handle Rasa messages
@app.route("/api/send_message", methods=["POST"])
def send_message():
    """Forward a message to its isolated Rasa conversation."""
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request body."}), 400

    message = data.get("message")
    context = data.get("context", {})
    session_id = validate_session_id(data.get("session_id"))

    if session_id is None:
        return jsonify({"error": "Invalid or missing session ID."}), 400

    if not isinstance(message, str) or not message.strip():
        return jsonify({"error": "Invalid or missing message."}), 400

    if not isinstance(context, dict):
        return jsonify({"error": "Invalid context."}), 400

    rasa_url = os.environ.get("RASA_URL", DEFAULT_RASA_URL)

    payload = {
        "sender": session_id,
        "message": message,
        "metadata": context,
    }

    try:
        response = requests.post(rasa_url, json=payload, timeout=30)
        response.raise_for_status()
        messages = response.json()

        if not messages and isinstance(message, str):
            try:
                knowledge = load_knowledge()
                result = lookup_disposal(message.strip(" .,!?"), knowledge)
            except KnowledgeBaseError:
                logger.exception("Could not load waste rules for fallback lookup")
            else:
                if isinstance(result, WasteRule):
                    messages = [
                        {"text": format_lookup_result(result, knowledge.fallback)},
                        {"text": "Anything else to throw away? Ask away!"},
                    ]

        return jsonify(process_rasa_response(messages, context))
        # old code, that led to problems with single item user messages
        """
        data = response.json()
        return jsonify(process_rasa_response(data, context))
        """
    except RequestException as e:
        error_message = f"Error communicating with Rasa server: {e!s}"
        logger.error(error_message)
        return jsonify(
            {
                "error": error_message,
                "context": context,
                "messages": [
                    {
                        "text": "I'm sorry, I encountered an error processing your request. Please try again later."
                    }
                ],
            }
        ), 500


def process_rasa_response(response, original_context):
    result = {"messages": [], "context": {**original_context}, "actions": []}

    if not response or len(response) == 0:
        result["messages"].append(
            {"text": "I didn't receive a proper response. Please try again."}
        )
        return result

    for item in response:
        if item.get("text"):
            result["messages"].append({"text": item["text"]})

        # Check for json_message format which is used by newer Rasa SDK
        if item.get("json_message"):
            json_data = item["json_message"]

            # Extract action information
            if json_data.get("action"):
                action = json_data["action"]
                result["actions"].append(action)

            # Update context with any new information
            if json_data.get("context"):
                result["context"].update(json_data["context"])

            # Continue processing other parts of the message
            continue

        # Handle legacy custom format
        if item.get("custom"):
            custom_data = item["custom"]
            if isinstance(custom_data, str):
                try:
                    custom_data = json.loads(custom_data)
                except json.JSONDecodeError:
                    logger.warning(f"Failed to decode custom JSON: {custom_data}")
                    continue

            if custom_data.get("action"):
                result["actions"].append(custom_data["action"])

            if custom_data.get("context"):
                result["context"].update(custom_data["context"])

        if item.get("image"):
            result["messages"].append({"type": "image", "url": item["image"]})

        if item.get("buttons"):
            last_message = (
                result["messages"][-1] if result["messages"] else {"text": ""}
            )
            last_message["buttons"] = item["buttons"]
            if not result["messages"] or result["messages"][-1] != last_message:
                result["messages"].append(last_message)

    return result


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "3000"))
    logger.info(f"Chatbot server running on http://localhost:{port}")
    logger.info("To use with Rasa, make sure to start the Rasa server with:")
    logger.info('  - rasa run --enable-api --cors "*"')
    app.run(debug=True, port=port)
