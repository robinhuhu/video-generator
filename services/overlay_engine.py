"""
浮动图层引擎（Overlay Engine）

支持在视频上叠加浮动元素：
- 贴纸/吉祥物（GIF/PNG）
- 章节标记（右上角）
- 新闻页眉（顶部半透明条）

输出 FFmpeg filter_complex 片段和额外 input 文件列表，
由 video_engine._final_composition 统一执行。
"""
import os
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont


def build_overlay_filters(
    overlays: list,
    duration: float,
    output_dir: str,
    canvas_w: int = 1080,
    canvas_h: int = 1920,
) -> Tuple[List[str], List[str], List[str]]:
    """将 overlay 配置编译为 FFmpeg filter_complex 片段。

    Args:
        overlays: overlay 配置列表
        duration: 视频总时长
        output_dir: 临时文件输出目录
        canvas_w: 画布宽度
        canvas_h: 画布高度

    Returns:
        (extra_inputs, filter_parts, temp_files)
        - extra_inputs: 额外的 FFmpeg -i 参数
        - filter_parts: filter_complex 片段列表
        - temp_files: 需要在合成后清理的临时文件
    """
    if not overlays:
        return [], [], []

    os.makedirs(output_dir, exist_ok=True)

    extra_inputs = []
    filter_parts = []
    temp_files = []
    # Track which input index to use (caller must tell us the base index)
    # We return offsets; the caller adds their base.

    for i, overlay in enumerate(overlays):
        overlay_type = (overlay.get("type", "") or "").strip().lower()

        if overlay_type == "sticker":
            inp, filt, temps = _build_sticker_overlay(overlay, i, duration, output_dir, canvas_w, canvas_h)
        elif overlay_type == "chapter_marker":
            inp, filt, temps = _build_chapter_overlay(overlay, i, duration, output_dir, canvas_w, canvas_h)
        elif overlay_type == "news_header":
            inp, filt, temps = _build_news_header_overlay(overlay, i, duration, output_dir, canvas_w, canvas_h)
        else:
            continue

        extra_inputs.extend(inp)
        filter_parts.extend(filt)
        temp_files.extend(temps)

    return extra_inputs, filter_parts, temp_files


def _build_sticker_overlay(
    overlay: dict, idx: int, duration: float, output_dir: str,
    canvas_w: int, canvas_h: int,
) -> Tuple[List[str], List[str], List[str]]:
    """构建贴纸/吉祥物覆盖层。"""
    path = overlay.get("path", "")
    if not path or not os.path.isfile(path):
        return [], [], []

    position = overlay.get("position", "bottom_right")
    size_pct = max(5, min(40, int(overlay.get("size_pct", 15) or 15)))
    start = float(overlay.get("start", 0.0) or 0.0)
    end = overlay.get("end")
    opacity = max(0.1, min(1.0, float(overlay.get("opacity", 0.9) or 0.9)))

    target_w = int(canvas_w * size_pct / 100)
    x, y = _resolve_position(position, canvas_w, canvas_h, target_w, target_w)

    enable = f"between(t,{start},{end})" if end else f"gte(t,{start})"

    # The input index placeholder will be replaced by caller
    filter_str = (
        f"scale={target_w}:-1,format=rgba,colorchannelmixer=aa={opacity}"
    )

    return (
        [path],
        [f"{{inp}}:{filter_str}[stk{idx}]",
         f"{{prev}}[stk{idx}]overlay={x}:{y}:enable='{enable}'{{next}}"],
        [],
    )


def _build_chapter_overlay(
    overlay: dict, idx: int, duration: float, output_dir: str,
    canvas_w: int, canvas_h: int,
) -> Tuple[List[str], List[str], List[str]]:
    """构建章节标记覆盖层。"""
    chapters = overlay.get("chapters", [])
    if not chapters:
        return [], [], []

    position = overlay.get("position", "top_right")
    font_size = int(overlay.get("font_size", 28) or 28)

    # Render chapter images
    chapter_images = []
    for ci, ch in enumerate(chapters):
        label = (ch.get("label", "") or "").strip()
        if not label:
            continue
        img_path = os.path.join(output_dir, f"_chapter_{idx}_{ci}.png")
        _render_chapter_image(label, img_path, font_size, canvas_w)
        chapter_images.append({
            "path": img_path,
            "t": float(ch.get("t", 0) or 0),
            "label": label,
        })

    if not chapter_images:
        return [], [], []

    # Build enable expression for each chapter
    inputs = []
    filters = []
    temp_files = []

    for ci, ch_img in enumerate(chapter_images):
        inputs.append(ch_img["path"])
        temp_files.append(ch_img["path"])

        t_start = ch_img["t"]
        # Chapter shows until next chapter starts (or end of video)
        if ci + 1 < len(chapter_images):
            t_end = chapter_images[ci + 1]["t"]
        else:
            t_end = duration

        x, y = _resolve_position(position, canvas_w, canvas_h, 280, 50)

        enable = f"between(t,{t_start},{t_end})"
        filters.append(
            f"{{prev}}[{{inp_label}}]overlay={x}:{y}:enable='{enable}'{{next}}"
        )

    return inputs, filters, temp_files


def _build_news_header_overlay(
    overlay: dict, idx: int, duration: float, output_dir: str,
    canvas_w: int, canvas_h: int,
) -> Tuple[List[str], List[str], List[str]]:
    """构建新闻页眉覆盖层。"""
    brand = (overlay.get("brand", "") or "").strip() or "News"
    show_date = overlay.get("show_date", True)

    img_path = os.path.join(output_dir, f"_news_header_{idx}.png")
    _render_news_header_image(brand, show_date, img_path, canvas_w)

    return (
        [img_path],
        [f"{{prev}}[{{inp_label}}]overlay=0:0{{next}}"],
        [img_path],
    )


def _resolve_position(
    position: str, canvas_w: int, canvas_h: int,
    elem_w: int, elem_h: int, margin: int = 24,
) -> Tuple[int, int]:
    """将位置名称转换为 x, y 坐标。"""
    pos = (position or "bottom_right").strip().lower()
    if pos == "top_left":
        return margin, margin
    elif pos == "top_right":
        return canvas_w - elem_w - margin, margin
    elif pos == "bottom_left":
        return margin, canvas_h - elem_h - margin
    elif pos == "bottom_right":
        return canvas_w - elem_w - margin, canvas_h - elem_h - margin
    elif pos == "top_center":
        return (canvas_w - elem_w) // 2, margin
    elif pos == "bottom_center":
        return (canvas_w - elem_w) // 2, canvas_h - elem_h - margin
    else:
        return canvas_w - elem_w - margin, canvas_h - elem_h - margin


def _render_chapter_image(
    label: str,
    output_path: str,
    font_size: int = 28,
    canvas_w: int = 1080,
):
    """用 Pillow 渲染章节标记 PNG（半透明背景 + 白色文字）。"""
    font = _load_font(font_size)
    dummy = Image.new("RGBA", (canvas_w, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    padding_x, padding_y = 20, 10
    img_w = tw + padding_x * 2
    img_h = th + padding_y * 2 + 4  # extra for circle indicator

    image = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Background pill
    draw.rounded_rectangle(
        [(0, 0), (img_w - 1, img_h - 1)],
        radius=min(14, img_h // 2),
        fill=(0, 0, 0, 160),
    )

    # Colored dot
    dot_r = 5
    dot_cx, dot_cy = padding_x // 2 + dot_r, img_h // 2
    draw.ellipse(
        [(dot_cx - dot_r, dot_cy - dot_r), (dot_cx + dot_r, dot_cy + dot_r)],
        fill=(0, 180, 255, 255),
    )

    # Text
    text_x = padding_x // 2 + dot_r * 2 + 8
    text_y = padding_y
    draw.text((text_x, text_y), label, font=font, fill=(255, 255, 255, 240))

    image.save(output_path, "PNG")


def _render_news_header_image(
    brand: str,
    show_date: bool,
    output_path: str,
    canvas_w: int = 1080,
):
    """渲染新闻风格页眉 PNG（半透明条）。"""
    from datetime import datetime

    header_h = 56
    image = Image.new("RGBA", (canvas_w, header_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Semi-transparent background bar
    draw.rectangle(
        [(0, 0), (canvas_w - 1, header_h - 1)],
        fill=(15, 15, 25, 180),
    )

    # Accent line at bottom
    draw.rectangle(
        [(0, header_h - 3), (canvas_w - 1, header_h - 1)],
        fill=(0, 160, 255, 200),
    )

    font_brand = _load_font(24)
    font_date = _load_font(18)

    # Brand name (left)
    draw.text((20, 14), brand, font=font_brand, fill=(255, 255, 255, 230))

    # Date (right)
    if show_date:
        date_str = datetime.now().strftime("%Y.%m.%d")
        bbox = draw.textbbox((0, 0), date_str, font=font_date)
        tw = bbox[2] - bbox[0]
        draw.text(
            (canvas_w - tw - 20, 18),
            date_str,
            font=font_date,
            fill=(180, 200, 220, 200),
        )

    # Red LIVE dot (optional flair)
    draw.ellipse(
        [(canvas_w - 80 - 20, 20), (canvas_w - 80 - 10, 30)],
        fill=(255, 40, 40, 200),
    )

    image.save(output_path, "PNG")


def _load_font(size: int):
    """Load a system font with fallback."""
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\Deng.ttf",
        r"C:\Windows\Fonts\simhei.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()
