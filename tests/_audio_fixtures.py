"""测试用音频夹具：生成真正可被 soundfile 解码的 WAV 字节。

背景：``save_uploaded_audio`` 对上传参考音频执行魔术字节 + 解码 + 时长 +
非静音四道 fail-closed 校验。过去各测试用「只有 RIFF/fmt 头的伪 WAV」当夹具，
在解码阶段就被判「参考音频无法解码或校验失败」，导致名称校验、授权、
异常脱敏等后续断言根本走不到。此模块提供一次生成、可复用的真实音频。
"""

from __future__ import annotations

import io
import math
import struct
import wave

#: 400 Hz @ 16 kHz → 每周期正好 40 个采样点，可按整周期复制，避免 1e5 次 sin 计算
_SAMPLES_PER_PERIOD = 40
_SAMPLE_RATE = 16000
_AMPLITUDE = 0.35  # 远高于 silence_rms_threshold=0.001


def make_wav_bytes(seconds: float = 3.5, sample_rate: int = _SAMPLE_RATE) -> bytes:
    """返回 16 bit 单声道正弦波 WAV 字节。

    Args:
        seconds: 时长（秒）。默认 3.5 s，高于默认下限 3 s、远低于上限 30 s。
        sample_rate: 采样率，默认 16 kHz。

    Returns:
        完整 WAV 文件内容（含 data 块），可直接作为 UploadFile 的字节。
    """
    one_period = b"".join(
        struct.pack("<h", int(_AMPLITUDE * 32767 * math.sin(2 * math.pi * i / _SAMPLES_PER_PERIOD)))
        for i in range(_SAMPLES_PER_PERIOD)
    )
    frames = one_period * (max(1, int(seconds * sample_rate)) // _SAMPLES_PER_PERIOD)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(frames)
    return buffer.getvalue()
