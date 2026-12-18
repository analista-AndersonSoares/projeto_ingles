"""Motor de síntese de voz (edge-tts) seguro para Windows e Streamlit."""

from __future__ import annotations

import asyncio
import hashlib
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import edge_tts

from src.database import DATA_DIR

AUDIO_CACHE_DIR = DATA_DIR / "audio_cache"
TEMP_ROLEPLAY_DIR = DATA_DIR / "temp_roleplay"

VOICE_OPTIONS = {
    "Feminina (Aria - US)": "en-US-AriaNeural",
    "Masculina (Christopher - US)": "en-US-ChristopherNeural",
}


async def _synthesize_to_file(text: str, voice: str, rate: str, output_path: Path) -> None:
    """Executa a geração assíncrona do áudio MP3 via edge-tts."""
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(output_path))


def _run_async_in_thread(coro_fn, *args) -> None:
    """Executa uma corrotina em uma thread isolada para evitar conflito de event loop no Streamlit."""

    def _runner() -> None:
        if sys.platform.startswith("win"):
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        asyncio.run(coro_fn(*args))

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_runner)
        future.result()


def speed_to_rate(speed: float) -> str:
    """Converte multiplicador de velocidade (ex: 0.8, 1.0, 1.1) para string do edge-tts."""
    percent = round((speed - 1.0) * 100)
    return f"{percent:+d}%"


def get_cached_chunk_audio(
    text: str,
    voice: str = "en-US-AriaNeural",
    rate: str = "+0%",
) -> bytes:
    """Gera (ou retorna do cache local) os bytes MP3 de um chunk."""
    AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_key = hashlib.sha256(f"{text}|{voice}|{rate}".encode("utf-8")).hexdigest()
    audio_path = AUDIO_CACHE_DIR / f"{cache_key}.mp3"

    if not audio_path.exists() or audio_path.stat().st_size == 0:
        _run_async_in_thread(_synthesize_to_file, text, voice, rate, audio_path)

    return audio_path.read_bytes()


def generate_roleplay_audio(
    text: str,
    turn_id: str,
    voice: str = "en-US-AriaNeural",
    rate: str = "+0%",
) -> bytes:
    """Gera áudio temporário para uma fala do roleplay e retorna os bytes MP3."""
    TEMP_ROLEPLAY_DIR.mkdir(parents=True, exist_ok=True)
    safe_id = hashlib.md5(f"{turn_id}|{text}|{voice}|{rate}".encode("utf-8")).hexdigest()
    audio_path = TEMP_ROLEPLAY_DIR / f"turn_{safe_id}.mp3"

    if not audio_path.exists() or audio_path.stat().st_size == 0:
        _run_async_in_thread(_synthesize_to_file, text, voice, rate, audio_path)

    return audio_path.read_bytes()


def clear_roleplay_temp_audio() -> None:
    """Limpa os áudios temporários de sessões anteriores de roleplay."""
    if TEMP_ROLEPLAY_DIR.exists():
        shutil.rmtree(TEMP_ROLEPLAY_DIR, ignore_errors=True)
    TEMP_ROLEPLAY_DIR.mkdir(parents=True, exist_ok=True)
