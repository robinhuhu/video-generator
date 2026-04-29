"""
焦点跟随镜头规划器（Focus Follow Camera Engine）

将 focus_points 关键帧编译为 FFmpeg zoompan 的动态表达式，
实现同一张图上分段式平移/缩放，引导观众视线。

技术方案：纯表达式（单次 zoompan），通过嵌套 if() 和线性插值
在帧级别精确控制 z/x/y 参数。
"""
from typing import Dict, List, Tuple


def validate_focus_points(focus_points: list, duration: float) -> list:
    """校验并规范化 focus_points。

    Rules:
    - 每个点必须有 t, x, y, zoom
    - t 在 [0, duration] 范围内
    - x, y 在 [0, 1] 范围内（归一化坐标）
    - zoom 在 [1.0, 4.0] 范围内
    - 至少需要 2 个点
    - 按 t 排序
    """
    if not focus_points or len(focus_points) < 2:
        raise ValueError("focus_points 至少需要 2 个关键帧")

    cleaned = []
    for i, fp in enumerate(focus_points):
        if not isinstance(fp, dict):
            raise ValueError(f"focus_points[{i}] 必须是字典")

        t = float(fp.get("t", 0))
        x = float(fp.get("x", 0.5))
        y = float(fp.get("y", 0.5))
        zoom = float(fp.get("zoom", 1.0))

        t = max(0.0, min(duration, t))
        x = max(0.0, min(1.0, x))
        y = max(0.0, min(1.0, y))
        zoom = max(1.0, min(4.0, zoom))

        cleaned.append({"t": t, "x": x, "y": y, "zoom": zoom})

    cleaned.sort(key=lambda p: p["t"])

    # 确保首帧 t=0
    if cleaned[0]["t"] > 0:
        first = dict(cleaned[0])
        first["t"] = 0.0
        cleaned.insert(0, first)

    # 确保尾帧 t>=duration（或接近）
    if cleaned[-1]["t"] < duration - 0.1:
        last = dict(cleaned[-1])
        last["t"] = duration
        cleaned.append(last)

    return cleaned


def compile_focus_expressions(
    focus_points: list,
    duration: float,
    fps: int = 30,
    canvas_w: int = 2160,
    canvas_h: int = 3840,
) -> Dict[str, str]:
    """将 focus_points 编译为 FFmpeg zoompan 的 z/x/y 表达式。

    Args:
        focus_points: 已验证的关键帧列表 [{t, x, y, zoom}, ...]
        duration: 场景总时长（秒）
        fps: 帧率
        canvas_w: zoompan 内部画布宽度
        canvas_h: zoompan 内部画布高度

    Returns:
        {"z": "...", "x": "...", "y": "..."} FFmpeg 表达式字符串
    """
    points = validate_focus_points(focus_points, duration)

    # 转化为帧号
    keyframes = []
    for p in points:
        frame = int(round(p["t"] * fps))
        keyframes.append({
            "frame": frame,
            "x": p["x"],
            "y": p["y"],
            "zoom": p["zoom"],
        })

    # 去重：如果两个关键帧帧号相同，保留后一个
    deduped = []
    for kf in keyframes:
        if deduped and deduped[-1]["frame"] == kf["frame"]:
            deduped[-1] = kf
        else:
            deduped.append(kf)
    keyframes = deduped

    if len(keyframes) < 2:
        # 退化为静态
        kf = keyframes[0]
        z_val = f"{kf['zoom']:.4f}"
        x_val = f"iw*{kf['x']:.4f}-(iw/zoom/2)"
        y_val = f"ih*{kf['y']:.4f}-(ih/zoom/2)"
        return {"z": f"'{z_val}'", "x": f"'{x_val}'", "y": f"'{y_val}'"}

    z_expr = _build_lerp_expr(keyframes, "zoom")
    x_expr = _build_position_expr(keyframes, "x", "iw")
    y_expr = _build_position_expr(keyframes, "y", "ih")

    return {"z": f"'{z_expr}'", "x": f"'{x_expr}'", "y": f"'{y_expr}'"}


def _build_lerp_expr(keyframes: list, field: str) -> str:
    """构建分段线性插值的 FFmpeg 表达式。

    生成形如：
        if(lt(on,F1), V0+(V1-V0)*on/F1,
          if(lt(on,F2), V1+(V2-V1)*(on-F1)/(F2-F1),
            V_last))

    其中 on 是当前帧号。
    """
    if len(keyframes) == 1:
        return f"{keyframes[0][field]:.4f}"

    return _build_lerp_recursive(keyframes, field, 0)


def _build_lerp_recursive(keyframes: list, field: str, seg_idx: int) -> str:
    """递归构建嵌套 if() 表达式。"""
    if seg_idx >= len(keyframes) - 1:
        # 最后一个关键帧，返回常量
        return f"{keyframes[-1][field]:.4f}"

    f_start = keyframes[seg_idx]["frame"]
    f_end = keyframes[seg_idx + 1]["frame"]
    v_start = keyframes[seg_idx][field]
    v_end = keyframes[seg_idx + 1][field]
    span = max(1, f_end - f_start)

    if abs(v_end - v_start) < 0.0001:
        # 值不变，简化表达式
        lerp = f"{v_start:.4f}"
    elif f_start == 0:
        # 第一段，on 直接从 0 开始
        lerp = f"{v_start:.4f}+{v_end - v_start:.4f}*on/{span}"
    else:
        lerp = f"{v_start:.4f}+{v_end - v_start:.4f}*(on-{f_start})/{span}"

    if seg_idx == len(keyframes) - 2:
        # 最后一个区间，不需要 if
        return lerp

    next_expr = _build_lerp_recursive(keyframes, field, seg_idx + 1)
    return f"if(lt(on,{f_end}),{lerp},{next_expr})"


def _build_position_expr(keyframes: list, field: str, dim: str) -> str:
    """构建焦点位置的 FFmpeg 表达式。

    焦点位置公式：pos = dim * focal_pct - (dim / zoom / 2)
    其中 focal_pct 通过分段线性插值计算。

    为了在 zoompan 中使用，x/y 需要相对于内部画布尺寸：
        x = iw * focal_x - iw/zoom/2
        y = ih * focal_y - ih/zoom/2
    """
    focal_expr = _build_lerp_expr(keyframes, field)

    # FFmpeg zoompan 中 zoom 变量名为 'zoom'
    return f"{dim}*({focal_expr})-({dim}/zoom/2)"


def get_focus_presets() -> Dict[str, list]:
    """返回预置的焦点运动模式。"""
    return {
        "scan_left_to_right": [
            {"t": 0.0, "x": 0.2, "y": 0.5, "zoom": 1.6},
            {"t": 1.0, "x": 0.8, "y": 0.5, "zoom": 1.6},
        ],
        "scan_top_to_bottom": [
            {"t": 0.0, "x": 0.5, "y": 0.2, "zoom": 1.5},
            {"t": 1.0, "x": 0.5, "y": 0.8, "zoom": 1.5},
        ],
        "zoom_to_detail": [
            {"t": 0.0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 0.4, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 0.7, "x": 0.5, "y": 0.4, "zoom": 2.0},
            {"t": 1.0, "x": 0.5, "y": 0.4, "zoom": 2.0},
        ],
        "overview_then_focus": [
            {"t": 0.0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 0.3, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 0.6, "x": 0.3, "y": 0.3, "zoom": 1.8},
            {"t": 0.8, "x": 0.7, "y": 0.6, "zoom": 2.0},
            {"t": 1.0, "x": 0.5, "y": 0.5, "zoom": 1.0},
        ],
        "three_point_scan": [
            {"t": 0.0, "x": 0.5, "y": 0.5, "zoom": 1.0},
            {"t": 0.25, "x": 0.3, "y": 0.3, "zoom": 1.8},
            {"t": 0.50, "x": 0.7, "y": 0.3, "zoom": 1.8},
            {"t": 0.75, "x": 0.5, "y": 0.7, "zoom": 1.8},
            {"t": 1.0, "x": 0.5, "y": 0.5, "zoom": 1.0},
        ],
    }


def resolve_focus_preset(preset_name: str, duration: float) -> list:
    """将预设名称和时长转换为实际的 focus_points。

    预设中的 t 值是 [0, 1] 归一化的，乘以 duration 得到实际时间。
    """
    presets = get_focus_presets()
    template = presets.get(preset_name)
    if not template:
        return []

    return [
        {"t": round(fp["t"] * duration, 2), "x": fp["x"], "y": fp["y"], "zoom": fp["zoom"]}
        for fp in template
    ]
