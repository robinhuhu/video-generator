"""
文字卡片生成器 - 生成带大字的竖屏图片（用于封面/结尾等纯文字分镜）
"""
import os
from PIL import Image, ImageDraw, ImageFont

from services.constants import OUTPUT_WIDTH as WIDTH, OUTPUT_HEIGHT as HEIGHT




# 默认样式
DEFAULT_BG_COLOR = (18, 20, 30)  # 深色背景
DEFAULT_TEXT_COLOR = (255, 255, 255)
ACCENT_COLOR = (108, 92, 231)  # 紫色强调


def _find_font(size: int):
    """查找可用的中文字体"""
    font_paths = [
        "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
        "C:/Windows/Fonts/msyhbd.ttc",     # 微软雅黑粗体
        "C:/Windows/Fonts/simhei.ttf",     # 黑体
        "C:/Windows/Fonts/simsun.ttc",     # 宋体
    ]
    for fp in font_paths:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def generate_text_card(
    text: str,
    output_path: str,
    bg_color: tuple = DEFAULT_BG_COLOR,
    text_color: tuple = DEFAULT_TEXT_COLOR,
    accent_line: bool = True,
    subtitle: str = "",
) -> str:
    """
    生成文字卡片图片

    参数:
        text: 主文字
        output_path: 输出路径
        bg_color: 背景颜色 RGB
        text_color: 文字颜色 RGB
        accent_line: 是否添加装饰线
        subtitle: 副标题文字
    """
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    img = Image.new("RGB", (WIDTH, HEIGHT), bg_color)
    draw = ImageDraw.Draw(img)

    # 主文字 - 智能分行
    font_size = 72
    font = _find_font(font_size)

    # 分行处理
    lines = _wrap_text(text, font, draw, WIDTH - 160)

    # 计算文字总高度
    line_height = font_size + 20
    total_text_height = len(lines) * line_height

    # 起始 Y 位置（居中偏上）
    start_y = (HEIGHT - total_text_height) // 2 - 60

    # 装饰线
    if accent_line:
        line_y = start_y - 40
        line_width = 80
        draw.rectangle(
            [(WIDTH // 2 - line_width // 2, line_y),
             (WIDTH // 2 + line_width // 2, line_y + 4)],
            fill=ACCENT_COLOR,
        )

    # 绘制主文字
    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        x = (WIDTH - text_w) // 2
        y = start_y + i * line_height
        draw.text((x, y), line, fill=text_color, font=font)

    # 副标题
    if subtitle:
        sub_font = _find_font(36)
        sub_bbox = draw.textbbox((0, 0), subtitle, font=sub_font)
        sub_w = sub_bbox[2] - sub_bbox[0]
        sub_x = (WIDTH - sub_w) // 2
        sub_y = start_y + total_text_height + 60
        draw.text((sub_x, sub_y), subtitle, fill=(140, 140, 160), font=sub_font)

    # 底部装饰线
    if accent_line:
        bottom_y = start_y + total_text_height + (120 if subtitle else 40)
        draw.rectangle(
            [(WIDTH // 2 - 40, bottom_y),
             (WIDTH // 2 + 40, bottom_y + 4)],
            fill=ACCENT_COLOR,
        )

    img.save(output_path, "PNG")
    return output_path


def _wrap_text(text: str, font, draw, max_width: int) -> list:
    """文字自动换行"""
    lines = []
    current = ""

    for char in text:
        test = current + char
        bbox = draw.textbbox((0, 0), test, font=font)
        w = bbox[2] - bbox[0]
        if w > max_width and current:
            lines.append(current)
            current = char
        else:
            current = test

    if current:
        lines.append(current)

    return lines
