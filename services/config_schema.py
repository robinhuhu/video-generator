"""
Template validation helpers for phase-3 productization.
"""

ALLOWED_TEMPLATE_TYPES = {"subtitle", "transition", "pacing", "intro_outro"}


def validate_template_payload(payload: dict, partial: bool = False):
    if not isinstance(payload, dict):
        raise ValueError("Template payload must be a JSON object")

    if partial and not payload:
        raise ValueError("Update payload cannot be empty")

    required_fields = ["name", "type", "config"]
    if not partial:
        missing = [k for k in required_fields if k not in payload]
        if missing:
            raise ValueError(f"Missing required fields: {', '.join(missing)}")

    if "type" in payload:
        template_type = payload["type"]
        if template_type not in ALLOWED_TEMPLATE_TYPES:
            raise ValueError(f"Unsupported template type: {template_type}")

    if "name" in payload and not str(payload["name"]).strip():
        raise ValueError("Template name cannot be empty")

    if "config" in payload and not isinstance(payload["config"], dict):
        raise ValueError("Template config must be an object")

    if "tags" in payload:
        tags = payload["tags"]
        if not isinstance(tags, list) or any(not isinstance(t, str) for t in tags):
            raise ValueError("Template tags must be an array of strings")

    if "version" in payload:
        version = payload["version"]
        if not isinstance(version, int) or version <= 0:
            raise ValueError("Template version must be a positive integer")

    if "enabled" in payload and not isinstance(payload["enabled"], bool):
        raise ValueError("Template enabled must be boolean")

    if "base_template_id" in payload:
        base_id = payload["base_template_id"]
        if base_id is not None and not isinstance(base_id, str):
            raise ValueError("base_template_id must be a string or null")


def validate_template_refs_payload(payload: dict):
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a JSON object")

    refs = payload.get("template_refs", {}) or {}
    overrides = payload.get("overrides", {}) or {}

    if not isinstance(refs, dict):
        raise ValueError("template_refs must be an object")
    if not isinstance(overrides, dict):
        raise ValueError("overrides must be an object")

    for key, value in refs.items():
        if key not in ALLOWED_TEMPLATE_TYPES:
            raise ValueError(f"Invalid template reference type: {key}")
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"template_refs.{key} must be a non-empty string")

    for key, value in overrides.items():
        if key not in ALLOWED_TEMPLATE_TYPES:
            raise ValueError(f"Invalid override type: {key}")
        if not isinstance(value, dict):
            raise ValueError(f"overrides.{key} must be an object")
