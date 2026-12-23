import os

from flask import Flask, jsonify
from mysql.connector import Error as MySQLError
from werkzeug.exceptions import HTTPException

from config import Config


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    app.json.sort_keys = False
    app.secret_key = os.urandom(24)   # signs the on-page messages

    from .routes import reports, tickets, users, web
    app.register_blueprint(users.bp, url_prefix="/api/users")
    app.register_blueprint(tickets.bp, url_prefix="/api/tickets")
    app.register_blueprint(reports.bp, url_prefix="/api/reports")

    app.register_blueprint(web.bp)

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    # Every error is returned as JSON
    @app.errorhandler(HTTPException)
    def http_error(err):
        return jsonify(error=err.description), err.code

    @app.errorhandler(MySQLError)
    def database_error(err):
        app.logger.exception("Database error")
        return jsonify(error="Database error"), 500

    return app
