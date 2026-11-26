"""上传文件魔数（文件头）校验：仅标准库，防止伪装扩展名上传。

白名单类型：jpeg / png / gif / webp / mp3 / wav / mp4
"""

# 常用类型分组，供各上传接口复用
IMAGE_TYPES = {"jpeg", "png", "gif", "webp"}
AUDIO_TYPES = {"mp3", "wav"}
VIDEO_TYPES = {"mp4"}


def guess_real_type(data: bytes) -> str | None:
    """按文件头魔数判断真实类型；无法识别返回 None。

    - JPEG: FF D8 FF
    - PNG:  89 50 4E 47
    - GIF:  47 49 46 38（GIF87a / GIF89a）
    - WebP: "RIFF"...."WEBP"
    - MP3:  "ID3" 或 0xFF + 0xE0-0xEF 帧同步
    - WAV:  "RIFF"...."WAVE"
    - MP4:  偏移 4 处为 "ftyp"
    """
    if not data:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] == b"\x89PNG":
        return "png"
    if data[:4] == b"GIF8":
        return "gif"
    if data[:3] == b"ID3":
        return "mp3"
    if len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        return "mp3"
    if len(data) >= 12 and data[:4] == b"RIFF":
        if data[8:12] == b"WEBP":
            return "webp"
        if data[8:12] == b"WAVE":
            return "wav"
    if len(data) >= 8 and data[4:8] == b"ftyp":
        return "mp4"
    return None


def verify_upload(data: bytes, allowed: set[str]) -> bool:
    """校验文件内容真实类型是否在 allowed 白名单内"""
    return guess_real_type(data) in allowed
