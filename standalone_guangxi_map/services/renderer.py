import os
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageColor, ImageDraw, ImageFont


DEFAULT_WIDTH = 1600
DEFAULT_HEIGHT = 900
DEFAULT_BG = "#f6f8fc"
DEFAULT_CARD_BG = "#ffffff"
DEFAULT_STROKE = "#9fb7c9"
DEFAULT_TEXT = "#23313f"
DEFAULT_MUTED = "#5b6976"


def render_region_infographic(
    output_path: str,
    *,
    title: str = "",
    subtitle: str = "",
    canvas: Optional[Dict] = None,
    map_config: Optional[Dict] = None,
    annotations: Optional[List[Dict]] = None,
) -> str:
    canvas = canvas or {}
    map_config = map_config or {}
    annotations = annotations or []

    width = max(800, int(canvas.get("width", DEFAULT_WIDTH) or DEFAULT_WIDTH))
    height = max(600, int(canvas.get("height", DEFAULT_HEIGHT) or DEFAULT_HEIGHT))
    bg_color = _parse_color(canvas.get("background", DEFAULT_BG), DEFAULT_BG)
    card_color = _parse_color(canvas.get("card_background", DEFAULT_CARD_BG), DEFAULT_CARD_BG)
    title_color = _parse_color(canvas.get("title_color", DEFAULT_TEXT), DEFAULT_TEXT)
    text_color = _parse_color(canvas.get("text_color", DEFAULT_TEXT), DEFAULT_TEXT)
    muted_color = _parse_color(canvas.get("muted_color", DEFAULT_MUTED), DEFAULT_MUTED)

    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
    image = Image.new("RGBA", (width, height), bg_color)
    draw = ImageDraw.Draw(image)

    margin = max(24, int(canvas.get("margin", 36) or 36))
    card_box = [margin, margin, width - margin, height - margin]
    shadow_box = [card_box[0] + 10, card_box[1] + 10, card_box[2] + 10, card_box[3] + 10]
    draw.rounded_rectangle(shadow_box, radius=28, fill=(18, 27, 38, 22))
    draw.rounded_rectangle(card_box, radius=28, fill=card_color, outline=(220, 228, 236, 255), width=2)

    title_font = _load_font(max(26, int(canvas.get("title_font_size", 36) or 36)), bold=True)
    subtitle_font = _load_font(max(16, int(canvas.get("subtitle_font_size", 18) or 18)))
    region_font = _load_font(max(13, int(map_config.get("region_font_size", 18) or 18)), bold=True)
    annotation_title_font = _load_font(max(15, int(canvas.get("annotation_title_size", 22) or 22)), bold=True)
    annotation_body_font = _load_font(max(12, int(canvas.get("annotation_body_size", 15) or 15)))

    header_top = card_box[1] + 26
    if title:
        title_bbox = draw.textbbox((0, 0), title, font=title_font)
        draw.text(((width - (title_bbox[2] - title_bbox[0])) / 2, header_top), title, font=title_font, fill=title_color)
        header_top += (title_bbox[3] - title_bbox[1]) + 8
    if subtitle:
        subtitle_bbox = draw.textbbox((0, 0), subtitle, font=subtitle_font)
        draw.text(((width - (subtitle_bbox[2] - subtitle_bbox[0])) / 2, header_top), subtitle, font=subtitle_font, fill=muted_color)
        header_top += (subtitle_bbox[3] - subtitle_bbox[1]) + 16

    map_box = _resolve_map_box(map_config, width, height, card_box, header_top)
    rendered_regions = _draw_regions(draw, map_config.get("regions", []) or [], map_box, region_font, text_color)
    _draw_annotations(draw, annotations, rendered_regions, map_box, (width, height), (annotation_title_font, annotation_body_font), muted_color, card_box)
    image.save(output_path, "PNG")
    return output_path


def _resolve_map_box(map_config: Dict, width: int, height: int, card_box: Sequence[int], header_top: int):
    raw_box = map_config.get("box") or {}
    x = int(raw_box.get("x", width * 0.17) or width * 0.17)
    y = int(raw_box.get("y", header_top + 24) or header_top + 24)
    w = int(raw_box.get("width", width * 0.56) or width * 0.56)
    max_h = card_box[3] - y - 28
    h = int(raw_box.get("height", min(height * 0.62, max_h)) or min(height * 0.62, max_h))
    return x, y, max(120, w), max(120, h)


def _draw_regions(draw, regions, map_box, region_font, text_color):
    x0, y0, w, h = map_box
    rendered = {}
    for idx, region in enumerate(regions):
        points = _normalize_polygon(region.get("polygon", []))
        if len(points) < 3:
            continue
        polygon = [(x0 + px * w, y0 + py * h) for px, py in points]
        draw.polygon(
            polygon,
            fill=_parse_color(region.get("fill", "#d9e9f7"), "#d9e9f7"),
            outline=_parse_color(region.get("stroke", DEFAULT_STROKE), DEFAULT_STROKE),
        )
        label = region.get("label_pos") if isinstance(region.get("label_pos"), (list, tuple)) else None
        label_xy = (x0 + label[0] * w, y0 + label[1] * h) if label else _polygon_centroid(polygon)
        name = str(region.get("name", "") or "").strip()
        if name:
            bbox = draw.textbbox((0, 0), name, font=region_font)
            draw.text((label_xy[0] - (bbox[2] - bbox[0]) / 2, label_xy[1] - (bbox[3] - bbox[1]) / 2), name, font=region_font, fill=text_color)
        rendered[str(region.get("id") or name or f"region_{idx}")] = {"label_xy": label_xy, "name": name}
    return rendered


def _draw_annotations(draw, annotations, rendered_regions, map_box, canvas_size, fonts, muted_color, card_box):
    title_font, body_font = fonts
    map_x, map_y, map_w, map_h = map_box
    _, height = canvas_size
    left_x = card_box[0] + 34
    right_x = map_x + map_w + 28
    top_y = card_box[1] + 110
    bottom_y = map_y + map_h + 22

    for idx, item in enumerate(annotations or []):
        region = rendered_regions.get(str(item.get("region_id", ""))) or {}
        anchor = region.get("label_xy", (map_x + map_w / 2, map_y + map_h / 2))
        side = str(item.get("side", "right") or "right").strip().lower()
        title = str(item.get("title", region.get("name", f"标注{idx + 1}")) or "").strip()
        lines = _wrap_lines(
            draw,
            [str(x).strip() for x in (item.get("lines", []) or []) if str(x).strip()],
            body_font,
            float(item.get("box_width", 220)) - 20,
        )
        accent = _parse_color(item.get("color", "#5aa9ff"), "#5aa9ff")
        line_color = _lighten_color(accent, 0.72)
        box_padding = 10

        if side == "left":
            box_x = float(item.get("x", left_x) or left_x)
            box_y = float(item.get("y", top_y + idx * 120) or top_y)
        elif side == "top":
            box_x = float(item.get("x", map_x + map_w * 0.5) or (map_x + map_w * 0.5))
            box_y = float(item.get("y", top_y) or top_y)
        elif side == "bottom":
            box_x = float(item.get("x", map_x + map_w * 0.5) or (map_x + map_w * 0.5))
            box_y = float(item.get("y", bottom_y) or bottom_y)
        else:
            box_x = float(item.get("x", right_x) or right_x)
            box_y = float(item.get("y", min(height - 120, top_y + idx * 120)) or top_y)

        title_bbox = draw.textbbox((0, 0), title, font=title_font)
        text_w = title_bbox[2] - title_bbox[0]
        title_h = title_bbox[3] - title_bbox[1]
        body_h = 0
        body_w = 0
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=body_font)
            body_w = max(body_w, bbox[2] - bbox[0])
            body_h += (bbox[3] - bbox[1]) + 4
        body_h = max(0, body_h - 4)
        card_w = max(float(item.get("box_width", 220) or 220), text_w + box_padding * 2, body_w + box_padding * 2)
        card_h = title_h + body_h + (8 if lines else 0) + box_padding * 2
        left = box_x if side in {"left", "right"} else box_x - card_w / 2
        top = box_y
        right = left + card_w
        bottom = top + card_h

        draw.rounded_rectangle((left, top, right, bottom), radius=12, fill=(255, 255, 255, 245), outline=(215, 227, 239, 255), width=1)
        draw.text((left + box_padding, top + box_padding), title, font=title_font, fill=accent)
        text_y = top + box_padding + title_h + 8
        for line in lines:
            draw.text((left + box_padding, text_y), line, font=body_font, fill=muted_color)
            bbox = draw.textbbox((0, 0), line, font=body_font)
            text_y += (bbox[3] - bbox[1]) + 4

        line_points = _annotation_connector(anchor, side, left, top, right, bottom)
        draw.line(line_points, fill=line_color, width=2)
        draw.ellipse((anchor[0] - 3, anchor[1] - 3, anchor[0] + 3, anchor[1] + 3), fill=line_color)


def _annotation_connector(anchor, side, left, top, right, bottom):
    ax, ay = anchor
    if side == "left":
        edge_x = right
        edge_y = top + min(24, max(14, (bottom - top) * 0.35))
        mid_x = edge_x + 12
        return [(ax, ay), (mid_x, ay), (mid_x, edge_y), (edge_x, edge_y)]
    if side == "top":
        edge_x = left + (right - left) / 2
        edge_y = bottom
        mid_y = edge_y + 12
        return [(ax, ay), (ax, mid_y), (edge_x, mid_y), (edge_x, edge_y)]
    if side == "bottom":
        edge_x = left + (right - left) / 2
        edge_y = top
        mid_y = edge_y - 12
        return [(ax, ay), (ax, mid_y), (edge_x, mid_y), (edge_x, edge_y)]
    edge_x = left
    edge_y = top + min(24, max(14, (bottom - top) * 0.35))
    mid_x = edge_x - 12
    return [(ax, ay), (mid_x, ay), (mid_x, edge_y), (edge_x, edge_y)]


def _wrap_lines(draw, lines, font, max_width):
    if max_width <= 0:
        return list(lines)
    wrapped = []
    for line in lines:
        current = ""
        for ch in line:
            candidate = current + ch
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if current and (bbox[2] - bbox[0]) > max_width:
                wrapped.append(current)
                current = ch
            else:
                current = candidate
        if current:
            wrapped.append(current)
    return wrapped


def _normalize_polygon(raw_points: Iterable) -> List[Tuple[float, float]]:
    out = []
    for pt in raw_points or []:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            continue
        out.append((float(pt[0]), float(pt[1])))
    return out


def _polygon_centroid(points):
    if not points:
        return 0.0, 0.0
    xs = [pt[0] for pt in points]
    ys = [pt[1] for pt in points]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def _parse_color(value, fallback: str):
    try:
        return ImageColor.getcolor(str(value or fallback), "RGBA")
    except Exception:
        return ImageColor.getcolor(fallback, "RGBA")


def _lighten_color(color, amount: float):
    r, g, b, a = color
    ratio = max(0.0, min(1.0, amount))
    return (
        int(r + (255 - r) * ratio),
        int(g + (255 - g) * ratio),
        int(b + (255 - b) * ratio),
        a,
    )


def _load_font(size: int, bold: bool = False):
    candidates = [
        os.path.join("resource", "fonts", "msyh.ttc"),
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\Dengb.ttf" if bold else r"C:\Windows\Fonts\Deng.ttf",
        r"C:\Windows\Fonts\simhei.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()
