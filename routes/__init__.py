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
    from routes.story_video import story_video_bp
    from routes.story_images import story_images_bp
    from routes.story_image_editor import story_image_editor_bp
    from routes.story_render import story_render_bp
    from routes.story_audio import story_audio_bp
    from routes.story_publish import story_publish_bp

    app.register_blueprint(projects_bp)
    app.register_blueprint(scenes_bp)
    app.register_blueprint(generation_bp)
    app.register_blueprint(timeline_bp)
    app.register_blueprint(templates_bp)
    app.register_blueprint(utils_bp)
    app.register_blueprint(story_video_bp)
    app.register_blueprint(story_images_bp)
    app.register_blueprint(story_image_editor_bp)
    app.register_blueprint(story_render_bp)
    app.register_blueprint(story_audio_bp)
    app.register_blueprint(story_publish_bp)
