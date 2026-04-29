"""
Blueprint registration for the video generator application.
"""


def register_blueprints(app):
    from routes.projects import projects_bp
    from routes.scenes import scenes_bp
    from routes.generation import generation_bp
    from routes.timeline import timeline_bp
    from routes.templates import templates_bp
    from routes.utils import utils_bp

    app.register_blueprint(projects_bp)
    app.register_blueprint(scenes_bp)
    app.register_blueprint(generation_bp)
    app.register_blueprint(timeline_bp)
    app.register_blueprint(templates_bp)
    app.register_blueprint(utils_bp)
