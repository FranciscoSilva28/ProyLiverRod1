"""Analizador de Tickets Liverpool — app factory de Flask."""

from flask import Flask

from app.config import Config


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    from app.routes.main import bp as main_bp
    from app.routes.analysis import bp as analysis_bp
    from app.routes.chat import bp as chat_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(analysis_bp, url_prefix="/analysis")
    app.register_blueprint(chat_bp, url_prefix="/chat")

    return app
