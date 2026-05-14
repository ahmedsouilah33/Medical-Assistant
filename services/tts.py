import io
import os
import shutil
import subprocess
import tempfile
from typing import Iterable

import imageio_ffmpeg
from gtts import gTTS

from services.language import detect_language


def _ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def text_to_mp3_bytes(text: str, lang: str, slow: bool = False) -> bytes:
    buf = io.BytesIO()
    gTTS(text=text, lang=lang, slow=slow).write_to_fp(buf)
    buf.seek(0)
    return buf.read()


def speak_text_to_mp3(text: str, lang: str | None = None, slow: bool = False) -> tuple[bytes, str]:
    """Synthèse vocale MP3 ; langue auto si non fournie."""
    resolved = lang or detect_language(text)
    return text_to_mp3_bytes(text, resolved, slow=slow), resolved


def silence_mp3_bytes(duration_ms: int) -> bytes:
    """Court silence en MP3 (via FFmpeg lavfi), sans pydub."""
    duration_ms = max(int(duration_ms), 1)
    dur_s = duration_ms / 1000.0
    ffmpeg = _ffmpeg_exe()
    tmp = tempfile.mkdtemp(prefix="tts_sil_")
    try:
        out_path = os.path.join(tmp, "silence.mp3")
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-t",
                str(dur_s),
                "-c:a",
                "libmp3lame",
                "-q:a",
                "9",
                out_path,
            ],
            check=True,
            capture_output=True,
        )
        with open(out_path, "rb") as f:
            return f.read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def merge_mp3_byte_parts(parts: list[bytes]) -> bytes:
    """Enchaîne plusieurs fichiers MP3 complets (bytes) en un seul MP3 via FFmpeg (sans ffprobe)."""
    if not parts:
        return silence_mp3_bytes(200)
    if len(parts) == 1:
        return parts[0]

    ffmpeg = _ffmpeg_exe()
    tmp = tempfile.mkdtemp(prefix="tts_merge_")
    try:
        cmd_in: list[str] = []
        for i, blob in enumerate(parts):
            p = os.path.join(tmp, f"part{i}.mp3")
            with open(p, "wb") as f:
                f.write(blob)
            cmd_in.extend(["-i", p])

        n = len(parts)
        fc = "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[outa]"
        out_path = os.path.join(tmp, "merged.mp3")
        cmd = [
            ffmpeg,
            "-y",
            *cmd_in,
            "-filter_complex",
            fc,
            "-map",
            "[outa]",
            "-c:a",
            "libmp3lame",
            "-q:a",
            "4",
            out_path,
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        with open(out_path, "rb") as f:
            return f.read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def segments_to_mp3_bytes(segments: Iterable[tuple[str, str]], pause_ms: int = 500) -> bytes:
    """Fusionne plusieurs segments (texte, langue) en un seul MP3 (FFmpeg embarqué, pas de ffprobe)."""
    segs = list(segments)
    if not segs:
        return silence_mp3_bytes(200)

    parts: list[bytes] = []
    for i, (t, lng) in enumerate(segs):
        parts.append(text_to_mp3_bytes(t, lng))
        if pause_ms > 0 and i < len(segs) - 1:
            parts.append(silence_mp3_bytes(pause_ms))

    return merge_mp3_byte_parts(parts)
