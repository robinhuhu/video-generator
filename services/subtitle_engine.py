"""
字幕引擎 - 生成 ASS 格式字幕（支持逐字高亮卡拉OK效果）
"""
import os
import re
from typing import List, Optional


def _ms_to_ass_time(ms: int) -> str:
    """将毫秒转换为 ASS 时间格式 H:MM:SS.cc"""
    total_seconds = ms / 1000.0
    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)
    seconds = total_seconds % 60
    return f"{hours}:{minutes:02d}:{seconds:05.2f}"


def _escape_ass(text: str) -> str:
    """转义 ASS 特殊字符"""
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _char_visual_width(char: str) -> float:
    if '\u4e00' <= char <= '\u9fff':
        return 1.0
    if char.isupper():
        return 0.75
    if char.islower() or char.isdigit():
        return 0.62
    if char.isspace():
        return 0.32
    return 0.5


def _tokenize_tts_text(text: str) -> List[str]:
    # Keep ASCII words intact so English tokens are never broken across lines.
    return re.findall(r"[A-Za-z0-9_+\-]+|[^\sA-Za-z0-9_+\-]", text or "")


def get_ass_header(
    font_size: int = 56,
    margin_l: int = 40,
    margin_r: int = 40,
    margin_v: int = 180,
    font_name: str = "Microsoft YaHei",
    primary_color: str = "FFFFFF",
    highlight_color: str = "00D4FF",
    outline_size: int = 3,
    shadow_size: int = 1,
) -> str:
    """动态生成包含自定义样式的 ASS 头部"""
    return f"""[Script Info]
Title: Video Subtitle
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},&H00{primary_color},&H000078FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline_size},{shadow_size},2,{margin_l},{margin_r},{margin_v},1
Style: Highlight,{font_name},{font_size},&H00{highlight_color},&H000078FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline_size},{shadow_size},2,{margin_l},{margin_r},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def generate_karaoke_ass(
    word_timestamps: List[dict],
    scene_offset_ms: int = 0,
    output_path: str = "subtitle.ass",
    font_size: int = 56,
    margin_l: int = 40,
    margin_r: int = 40,
    margin_v: int = 180,
    max_chars_per_line: int = 14,
    font_name: str = "Microsoft YaHei",
    primary_color: str = "FFFFFF",
    highlight_color: str = "00D4FF",
    outline_size: int = 3,
    shadow_size: int = 1,
) -> str:
    """
    生成带逐字高亮效果的 ASS 字幕文件

    参数:
        word_timestamps: 逐字时间戳列表 [{text, offset_ms, duration_ms}, ...]
        scene_offset_ms: 该分镜在总视频中的起始偏移（毫秒）
        output_path: 输出文件路径
        highlight_color: 高亮颜色（BGR 格式，ASS标准）
        base_color: 基础颜色
        font_size: 字体大小
        max_chars_per_line: 每行最大字数

    返回:
        ASS 文件路径
    """
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    # 将词按行分组
    lines = _split_into_lines(word_timestamps, max_chars_per_line)

    events = []
    for line_words in lines:
        if not line_words:
            continue

        line_start_ms = line_words[0]["offset_ms"] + scene_offset_ms
        line_end_ms = line_words[-1]["offset_ms"] + line_words[-1]["duration_ms"] + scene_offset_ms
        # 延长显示尾部 500ms
        line_end_ms += 500

        start_time = _ms_to_ass_time(line_start_ms)
        end_time = _ms_to_ass_time(line_end_ms)

        # 构建卡拉OK效果文本
        karaoke_parts = []
        for word in line_words:
            # \kf 是渐变高亮标签，时间单位是厘秒 (centiseconds)
            dur_cs = max(1, word["duration_ms"] // 10)
            escaped_text = _escape_ass(word["text"])
            karaoke_parts.append(f"{{\\kf{dur_cs}}}{escaped_text}")

        text = "".join(karaoke_parts)
        # ASS 的颜色是 BGR 顺序，前加 &H00
        event_line = f"Dialogue: 0,{start_time},{end_time},Default,,0,0,0,,{text}"
        events.append(event_line)

    # 写入文件
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(get_ass_header(font_size, margin_l, margin_r, margin_v, font_name, primary_color, highlight_color, outline_size, shadow_size))
        for event in events:
            f.write(event + "\n")

    return output_path


def generate_simple_ass(
    word_timestamps: List[dict],
    scene_offset_ms: int = 0,
    output_path: str = "subtitle.ass",
    font_size: int = 56,
    margin_l: int = 40,
    margin_r: int = 40,
    margin_v: int = 180,
    max_chars_per_line: int = 14,
    font_name: str = "Microsoft YaHei",
    primary_color: str = "FFFFFF",
    highlight_color: str = "00D4FF",
    outline_size: int = 3,
    shadow_size: int = 1,
) -> str:
    """
    生成简单字幕（无逐字高亮，整句显示）

    用于不需要卡拉OK效果的场景
    """
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    lines = _split_into_lines(word_timestamps, max_chars_per_line)
    events = []

    for line_words in lines:
        if not line_words:
            continue

        line_start_ms = line_words[0]["offset_ms"] + scene_offset_ms
        line_end_ms = line_words[-1]["offset_ms"] + line_words[-1]["duration_ms"] + scene_offset_ms
        line_end_ms += 500

        start_time = _ms_to_ass_time(line_start_ms)
        end_time = _ms_to_ass_time(line_end_ms)

        text = "".join(_escape_ass(w["text"]) for w in line_words)
        event_line = f"Dialogue: 0,{start_time},{end_time},Default,,0,0,0,,{text}"
        events.append(event_line)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(get_ass_header(font_size, margin_l, margin_r, margin_v, font_name, primary_color, highlight_color, outline_size, shadow_size))
        for event in events:
            f.write(event + "\n")

    return output_path


def generate_multi_scene_ass(
    scenes_data: List[dict],
    output_path: str = "subtitle.ass",
    font_size: int = 56,
    margin_l: int = 40,
    margin_r: int = 40,
    margin_v: int = 180,
    max_chars_per_line: int = 14,
    font_name: str = "Microsoft YaHei",
    primary_color: str = "FFFFFF",
    highlight_color: str = "00D4FF",
    outline_size: int = 3,
    shadow_size: int = 1,
    subtitle_mode: str = "plain",
) -> str:
    """
    为多个分镜生成合并的 ASS 字幕文件

    参数:
        scenes_data: [{"word_timestamps": [...], "offset_ms": 分镜起始时间}, ...]
        subtitle_mode: "plain"（静态文字）或 "karaoke"（逐字高亮）
    """
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    all_events = []
    subtitle_y = max(font_size + 24, 1920 - margin_v - int(font_size * 1.9))

    for scene in scenes_data:
        word_ts = scene.get("word_timestamps", [])
        offset_ms = scene.get("offset_ms", 0)

        if not word_ts:
            continue

        # 强制将时间戳细化到字符级别
        char_level_ts = []
        for w in word_ts:
            w_text = w.get("text", "")
            w_offset = w.get("offset_ms", 0)
            w_dur = w.get("duration_ms", 0)

            tokens = _tokenize_tts_text(w_text)
            if len(tokens) <= 1:
                char_level_ts.append(w)
            else:
                total_units = max(1.0, sum(max(_char_visual_width(ch), 0.6) for token in tokens for ch in token))
                offset_cursor = w_offset
                for token in tokens:
                    token_units = max(0.6, sum(max(_char_visual_width(ch), 0.6) for ch in token))
                    token_dur = max(30, int(round(w_dur * (token_units / total_units))))
                    char_level_ts.append({
                        "text": token,
                        "offset_ms": offset_cursor,
                        "duration_ms": token_dur
                    })
                    offset_cursor += token_dur

        lines = _split_into_lines(char_level_ts, max_chars_per_line)

        for i, line_words in enumerate(lines):
            if not line_words:
                continue

            line_start_ms = line_words[0]["offset_ms"] + offset_ms
            line_end_ms = line_words[-1]["offset_ms"] + line_words[-1]["duration_ms"] + offset_ms
            line_end_ms += 120

            # 防止时间重叠
            if i + 1 < len(lines) and lines[i + 1]:
                next_line_start_ms = lines[i + 1][0]["offset_ms"] + offset_ms
                if line_end_ms >= next_line_start_ms:
                    line_end_ms = max(line_start_ms + 60, next_line_start_ms - 30)

            start_time = _ms_to_ass_time(line_start_ms)
            end_time = _ms_to_ass_time(line_end_ms)

            if subtitle_mode == "karaoke":
                # 卡拉OK模式：使用 \kf 标签实现逐字高亮过渡
                karaoke_parts = []
                for word in line_words:
                    dur_cs = max(1, word.get("duration_ms", 100) // 10)
                    escaped = _escape_ass(word["text"])
                    karaoke_parts.append(f"{{\\kf{dur_cs}}}{escaped}")
                text = f"{{\\q2\\an8\\pos(540,{subtitle_y})\\fsp0}}" + "".join(karaoke_parts)
            else:
                # Plain 模式：静态文字
                plain_text = "".join(_escape_ass(word["text"]) for word in line_words)
                text = f"{{\\q2\\an8\\pos(540,{subtitle_y})\\fsp0}}{plain_text}"

            event_line = f"Dialogue: 0,{start_time},{end_time},Default,,{margin_l},{margin_r},{margin_v},,{text}"
            all_events.append(event_line)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(get_ass_header(font_size, margin_l, margin_r, margin_v, font_name, primary_color, highlight_color, outline_size, shadow_size))
        for event in all_events:
            f.write(event + "\n")

    return output_path


def _split_into_lines(word_timestamps: List[dict], max_chars: int) -> List[List[dict]]:
    """
    将逐字时间戳按最大字数分行

    智能分句：优先在标点符号处断行
    """
    punctuation = set("，。！？；：、,!?;:")
    lines = []
    current_line = []
    current_len = 0.0

    for word in word_timestamps:
        text = word["text"]
        current_line.append(word)
        
        # 中文字符视作宽字符（权重 1.0），英文字母视作窄字符（权重 0.5）
        for char in text:
            current_len += _char_visual_width(char)

        # 在长句标点处换行（如果长度已经达到一半以上）
        # 或者长度已经达到最大字数限制
        # 注意：如果当前字本身就是标点，我们通常希望它和前面连在一起，不要作为新行的开头
        # 我们会在【下一个】字进来时换行，或者当期字不仅是标点且后面没有内容
        
        stripped = text.rstrip()
        is_punctuation = stripped and stripped[-1] in punctuation
        
        # 换行条件：
        # 1. 达到半长且当前字是标点，此时正好把标点放在这一行末尾停顿。
        # 2. 达到最大长度，但也要尽量避免把英文单词切断（这里简单处理，主要防中文大字越界）。
        if (is_punctuation and current_len >= max_chars * 0.65) or (current_len >= max_chars * 0.9):
            # 看看下一个词是不是纯标点，如果是，应该先把它吸进来再换行。
            # 但这里是在循环体内部，我们没法偷看下一个词。
            # 更简单的做法：如果当前已经达到换行条件，我们就把它推入 lines
            lines.append(current_line)
            current_line = []
            current_len = 0

    if current_line:
        # 清理可能残留的空行
        lines.append(current_line)

    # 后处理：修复标点符号开头的孤立行
    final_lines = []
    for line in lines:
        if not line:
            continue
        # 如果这一行的第一个词是标点，并且有上一行
        if final_lines and line[0]["text"].strip() in punctuation:
            # 把这个标点附着到上一行的末尾
            final_lines[-1].append(line[0])
            if len(line) > 1:
                final_lines.append(line[1:])
        else:
            final_lines.append(line)

    return final_lines
