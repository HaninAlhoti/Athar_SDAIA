"""Web interface. Run: python app.py, then open http://127.0.0.1:5000"""
import secrets

from flask import Flask, request

import view
import workflow

app = Flask(__name__)
TOKEN = secrets.token_hex(16)  # stops other websites from submitting our forms


@app.route("/", methods=["GET", "POST"])
def home():
    text, role = view.EXAMPLES["Cancel after shipping"], "project_manager"
    result, message = None, None
    if request.method == "POST":
        if request.form.get("token") != TOKEN:
            return "Please reload the page.", 403
        text, role = request.form.get("text", ""), request.form.get("role", "viewer")
        if "decision" in request.form:
            message = workflow.decide(request.form.get("id"), request.form["decision"] == "approve", role)
        else:
            result = workflow.analyze(text, role)
    body = view.render(result, text, message, role, form=True, token=TOKEN)
    return f'<!doctype html><meta charset="utf-8"><title>Athar</title><body style="margin:0;background:#f7f5f0">{body}'


if __name__ == "__main__":
    app.run(port=5000)
