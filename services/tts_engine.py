"""
TTS 引擎 - 基于 edge-tts 的语音合成服务
支持中文多音色、逐字时间戳输出
"""
import asyncio
import json
import os
import hashlib
import tempfile
from typing import List, Dict, Optional
from dataclasses import dataclass

import edge_tts


# 可用的中文语音列表
CHINESE_VOICES = {
    "xiaoxiao": "zh-CN-XiaoxiaoNeural",
    "xiaoyi": "zh-CN-XiaoyiNeural",
    "yunjian": "zh-CN-YunjianNeural",
    "yunxi": "zh-CN-YunxiNeural",
    "yunxia": "zh-CN-YunxiaNeural",
    "yunyang": "zh-CN-YunyangNeural",
    "xiaobei": "zh-CN-liaoning-XiaobeiNeural",
    "xiaoni": "zh-CN-shaanxi-XiaoniNeural",
    "hiugaai": "zh-HK-HiuGaaiNeural",
    "hiumaan": "zh-HK-HiuMaanNeural",
    "wanlung": "zh-HK-WanLungNeural",
    "hsiaochen": "zh-TW-HsiaoChenNeural",
    "hsiaoyu": "zh-TW-HsiaoYuNeural",
    "yunjhe": "zh-TW-YunJheNeural",
}

DEFAULT_VOICE = "zh-CN-YunxiNeural"


class WordTimestamp:
    """单个词/字的时间戳"""
    def __init__(self, text: str, offset_ms: int, duration_ms: int):
        self.text = text
        self.offset_ms = offset_ms
        self.duration_ms = duration_ms

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "offset_ms": self.offset_ms,
            "duration_ms": self.duration_ms,
        }


class TTSResult:
    """TTS 合成结果"""
    def __init__(self, audio_path: str, word_timestamps: List[WordTimestamp], duration_ms: int):
        self.audio_path = audio_path
        self.word_timestamps = word_timestamps
        self.duration_ms = duration_ms

    def to_dict(self) -> dict:
        return {
            "audio_path": self.audio_path,
            "duration_ms": self.duration_ms,
            "word_timestamps": [w.to_dict() for w in self.word_timestamps],
        }


def _align_timestamps(
    word_boundaries: List[WordTimestamp],
    sentence_boundaries: List[WordTimestamp],
) -> List[WordTimestamp]:
    """从 WordBoundary 和 SentenceBoundary 中推导出最终的逐字时间戳。

    逻辑：
    1. 对于每个 SentenceBoundary，查找其时间范围内的 WordBoundary
    2. 如果有匹配到的 WordBoundary（英文），直接使用
    3. 如果没有（中文 API 仅返回 SentenceBoundary），将句子拆分为单字并平分时间
    4. 兜底：如果完全没有 SentenceBoundary，直接使用 word_boundaries
    """
    final: List[WordTimestamp] = []

    for sentence in sentence_boundaries:
        sent_start = sentence.offset_ms
        sent_end = sentence.offset_ms + sentence.duration_ms
        words_in_sent = [w for w in word_boundaries if w.offset_ms >= sent_start and w.offset_ms < sent_end]

        if words_in_sent:
            final.extend(words_in_sent)
        else:
            text = sentence.text
            char_count = len(text)
            if char_count > 0:
                dur_per_char = sentence.duration_ms // char_count
                for i, char in enumerate(text):
                    final.append(WordTimestamp(
                        text=char,
                        offset_ms=sent_start + i * dur_per_char,
                        duration_ms=dur_per_char,
                    ))

    if not final:
        final = list(word_boundaries)

    return final


async def _synthesize(text: str, voice: str, rate: str, volume: str, pitch: str, output_path: str) -> TTSResult:
    """异步合成语音并收集逐字时间戳（含重试）"""
    max_retries = 3

    for attempt in range(max_retries):
        try:
            communicate = edge_tts.Communicate(text, voice, rate=rate, volume=volume, pitch=pitch)

            word_boundaries: List[WordTimestamp] = []
            sentence_boundaries: List[WordTimestamp] = []
            max_end_ms = 0

            with open(output_path, "wb") as f:
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        f.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        offset_ms = chunk["offset"] // 10000
                        duration_ms = chunk["duration"] // 10000
                        word_boundaries.append(WordTimestamp(chunk["text"], offset_ms, duration_ms))
                    elif chunk["type"] == "SentenceBoundary":
                        offset_ms = chunk["offset"] // 10000
                        duration_ms = chunk["duration"] // 10000
                        sentence_boundaries.append(WordTimestamp(chunk["text"], offset_ms, duration_ms))

            final_word_timestamps = _align_timestamps(word_boundaries, sentence_boundaries)

            for w in final_word_timestamps:
                end_ms = w.offset_ms + w.duration_ms
                if end_ms > max_end_ms:
                    max_end_ms = end_ms

            return TTSResult(output_path, final_word_timestamps, max_end_ms)

        except Exception as e:
            if attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)  # 2s, 4s
                print(f"[TTS] 第 {attempt+1} 次连接失败: {e}，{wait}s 后重试...")
                await asyncio.sleep(wait)
            else:
                raise RuntimeError(f"TTS 连接失败（已重试 {max_retries} 次）: {e}")


def synthesize_speech(
    text: str,
    output_path: str,
    voice: str = DEFAULT_VOICE,
    rate: str = "+0%",
    volume: str = "+0%",
    pitch: str = "+0Hz",
) -> TTSResult:
    """
    合成语音（同步接口）

    参数:
        text: 要合成的文本
        output_path: 输出音频文件路径（.mp3）
        voice: 语音名称
        rate: 语速调整（如 "+10%", "-5%"）

    返回:
        TTSResult 包含音频路径和逐字时间戳
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # 解析语音名称快捷方式
    if voice in CHINESE_VOICES:
        voice = CHINESE_VOICES[voice]

    return asyncio.run(_synthesize(text, voice, rate, volume, pitch, output_path))


async def _synthesize_multi_role(dialogues: List[Dict], output_path: str) -> TTSResult:
    """
    合成多角色语音（支持 easyVoice 风格的 JSON 数组）
    按顺序合成每个角色的音频并以二进制直接追加的方式合并，自动偏移时间戳。
    """
    all_timestamps: List[WordTimestamp] = []
    current_time_offset_ms = 0

    out_dir = os.path.dirname(output_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    # 我们直接打开合并后的文件用于追加流，因为 edge-tts 输出的是纯音频流数据（可以无缝拼接）
    with open(output_path, "wb") as f_out:
        for i, diag in enumerate(dialogues):
            text = diag.get("text", "").strip()
            if not text:
                continue
                
            voice = diag.get("voice", DEFAULT_VOICE)
            if voice in CHINESE_VOICES:
               voice = CHINESE_VOICES[voice]
               
            rate = diag.get("rate", "+0%")
            volume = diag.get("volume", "+0%")
            pitch = diag.get("pitch", "+0Hz")
            
            max_retries = 3
            part_max_end_ms = 0
            part_word_timestamps: List[WordTimestamp] = []
            
            for attempt in range(max_retries):
                try:
                    communicate = edge_tts.Communicate(text, voice, rate=rate, volume=volume, pitch=pitch)
                    word_boundaries: List[WordTimestamp] = []
                    sentence_boundaries: List[WordTimestamp] = []
                    
                    # 当前段的最大时间，用于累加 offset
                    part_max_end_ms = 0
                    
                    async for chunk in communicate.stream():
                        if chunk["type"] == "audio":
                            f_out.write(chunk["data"])
                        elif chunk["type"] == "WordBoundary":
                            offset_ms = chunk["offset"] // 10000
                            duration_ms = chunk["duration"] // 10000
                            word_boundaries.append(WordTimestamp(chunk["text"], offset_ms, duration_ms))
                        elif chunk["type"] == "SentenceBoundary":
                            offset_ms = chunk["offset"] // 10000
                            duration_ms = chunk["duration"] // 10000
                            sentence_boundaries.append(WordTimestamp(chunk["text"], offset_ms, duration_ms))
                    
                    final_word_timestamps = _align_timestamps(word_boundaries, sentence_boundaries)
                        
                    for w in final_word_timestamps:
                        end_ms = w.offset_ms + w.duration_ms
                        if end_ms > part_max_end_ms:
                            part_max_end_ms = end_ms
                            
                    part_word_timestamps = final_word_timestamps
                    break
                except Exception as e:
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** (attempt + 1))
                    else:
                        raise RuntimeError(f"片段 {i} TTS 失败: {e}")
                        
            # 将该片段的逐字时间戳加上总偏移后保存
            for w in part_word_timestamps:
                all_timestamps.append(WordTimestamp(
                    text=w.text,
                    offset_ms=w.offset_ms + current_time_offset_ms,
                    duration_ms=w.duration_ms
                ))
                
            # 每合成一段，总的音频偏移量加上该段的播放时长
            current_time_offset_ms += part_max_end_ms

    return TTSResult(output_path, all_timestamps, current_time_offset_ms)


def synthesize_multi_role_speech(
    dialogues: List[Dict],
    output_path: str,
) -> TTSResult:
    """
    合成多角色语音（同步接口）
    参数:
        dialogues: [{"text": "你好", "voice": "zh-CN-YunxiNeural", "rate": "+0%", ...}]
        output_path: 最终音频存放路径
    """
    out_dir = os.path.dirname(output_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    return asyncio.run(_synthesize_multi_role(dialogues, output_path))


def synthesize_scenes(
    scenes: List[Dict],
    output_dir: str,
    voice: str = DEFAULT_VOICE,
    rate: str = "+0%",
) -> List[TTSResult]:
    """
    批量合成多个分镜的语音

    参数:
        scenes: 分镜列表，每个包含 "script" 字段
        output_dir: 输出目录
        voice: 语音名称
        rate: 语速

    返回:
        每个分镜对应的 TTSResult 列表
    """
    os.makedirs(output_dir, exist_ok=True)
    results = []

    for i, scene in enumerate(scenes):
        script = scene.get("script", "").strip()
        if not script:
            results.append(None)
            continue

        audio_path = os.path.join(output_dir, f"scene_{i + 1:03d}.mp3")
        result = synthesize_speech(script, audio_path, voice, rate)
        results.append(result)

    return results


def get_available_voices() -> Dict[str, str]:
    """返回可用的中文语音列表"""
    return CHINESE_VOICES.copy()


def probe_speech_duration_ms(
    text: str = "",
    dialogues: Optional[List[Dict]] = None,
    voice: str = DEFAULT_VOICE,
    rate: str = "+0%",
    volume: str = "+0%",
    pitch: str = "+0Hz",
) -> int:
    """Measure synthesized speech duration, reusing a temp cache when available."""
    payload = {
        "text": (text or "").strip(),
        "dialogues": dialogues if isinstance(dialogues, list) else [],
        "voice": voice or DEFAULT_VOICE,
        "rate": rate or "+0%",
        "volume": volume or "+0%",
        "pitch": pitch or "+0Hz",
    }
    if not payload["text"] and not payload["dialogues"]:
        return 0

    cache_key = hashlib.md5(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    output_path = os.path.join(tempfile.gettempdir(), f"tts_probe_{cache_key}.mp3")

    if os.path.isfile(output_path):
        try:
            from services.ffmpeg_utils import get_duration

            return int(round(max(0.0, get_duration(output_path)) * 1000))
        except Exception:
            pass

    if payload["dialogues"]:
        result = synthesize_multi_role_speech(payload["dialogues"], output_path)
    else:
        result = synthesize_speech(
            payload["text"],
            output_path,
            payload["voice"],
            payload["rate"],
            payload["volume"],
            payload["pitch"],
        )
    return int(result.duration_ms or 0)
