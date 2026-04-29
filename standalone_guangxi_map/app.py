from pathlib import Path
import uuid

from flask import Flask, jsonify, render_template, request, send_from_directory

from services.echarts_decoder import feature_regions_from_echarts_map, load_echarts_map_from_js
from services.renderer import render_region_infographic


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

app = Flask(__name__, template_folder=str(BASE_DIR / "templates"), static_folder=str(BASE_DIR / "static"))


def _to_text(value, default=""):
    return str(value if value is not None else default).strip()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/render", methods=["POST"])
def render():
    data = request.get_json(silent=True) or {}
    map_js_path = Path(_to_text(data.get("echarts_map_js_path")))
    if not map_js_path.is_file():
        return jsonify({"error": f"地图文件不存在: {map_js_path}"}), 400

    try:
        echarts_map = load_echarts_map_from_js(str(map_js_path))
        base_regions = feature_regions_from_echarts_map(echarts_map)
    except Exception as exc:
        return jsonify({"error": f"地图解析失败: {exc}"}), 400

    region_styles = data.get("region_styles") or {}
    final_regions = []
    for item in base_regions:
        style = region_styles.get(item["id"], {}) or region_styles.get(item["name"], {}) or {}
        merged = dict(item)
        merged["name"] = _to_text(style.get("name"), item["name"]) or item["name"]
        merged["fill"] = style.get("fill", style.get("color", "#d9e9f7"))
        merged["stroke"] = style.get("stroke", "#9fb7c9")
        if style.get("label_pos") is not None:
            merged["label_pos"] = style.get("label_pos")
        final_regions.append(merged)

    filename = f"guangxi_{uuid.uuid4().hex[:8]}.png"
    output_path = OUTPUT_DIR / filename
    try:
        render_region_infographic(
            str(output_path),
            title=_to_text(data.get("title")),
            subtitle=_to_text(data.get("subtitle")),
            canvas=data.get("canvas") or {},
            map_config={
                **(data.get("map") or {}),
                "regions": final_regions,
            },
            annotations=data.get("annotations") or [],
        )
    except Exception as exc:
        return jsonify({"error": f"图片生成失败: {exc}"}), 500

    return jsonify(
        {
            "ok": True,
            "filename": filename,
            "image_url": f"/output/{filename}",
            "path": str(output_path),
        }
    )


@app.route("/output/<path:name>")
def output_file(name):
    return send_from_directory(OUTPUT_DIR, name)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5560, debug=True)
