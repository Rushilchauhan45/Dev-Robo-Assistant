from __future__ import annotations

import asyncio
import os
import tempfile
import threading
from datetime import datetime
from typing import Optional

import edge_tts
import pygame


class VoiceEngine:
    """edge-tts voice with pygame playback, non-blocking."""

    def __init__(self, voice: str = "en-US-GuyNeural", style: str = "newscast") -> None:
        self.voice = voice
        
        self.pitch = "-5Hz"
        self.rate = "-10%"
        self._mixer_ready = False
        self._ensure_mixer()

    def speak_reminder(self, name: str, task_title: str, remaining: int, unit: str = "minutes") -> None:
        self._ensure_mixer()
        if not self._mixer_ready:
            print("[voice] mixer not ready; skipping reminder")
            return
        if unit == "minutes":
            if remaining <= 0:
                timing = "now"
            else:
                timing = f"in {remaining} minutes"
        elif unit == "days":
            timing = f"in {remaining} day{'s' if remaining != 1 else ''}"
        elif unit == "weeks":
            timing = f"in {remaining} week{'s' if remaining != 1 else ''}"
        else:
            timing = "soon"

        message = (
            f"Attention {name}. Task alert. {task_title} is due {timing}. "
            "Please complete your pending work immediately."
        )
        self._run_async(message)

    def speak_greeting_for_now(self) -> None:
        self._ensure_mixer()
        if not self._mixer_ready:
            print("[voice] mixer not ready; skipping greeting")
            return
        now = datetime.now().hour
        if 5 <= now < 12:
            greeting = "Good morning"
        elif 12 <= now < 18:
            greeting = "Good afternoon"
        else:
            greeting = "Good evening"
        message = f"{greeting}. Systems online. Awaiting your commands."
        self._run_async(message)

    def _run_async(self, text: str) -> None:
        threading.Thread(
            target=lambda: asyncio.run(self._synthesize_and_play(text)),
            daemon=True,
            name="VoiceEngineThread",
        ).start()

    def _ensure_mixer(self) -> None:
        if self._mixer_ready:
            return
        try:
            pygame.mixer.init()
            self._mixer_ready = True
        except Exception as exc:
            print(f"[voice] mixer init failed: {exc}")
            self._mixer_ready = False

    async def _synthesize_and_play(self, text: str) -> None:
        self._ensure_mixer()
        if not self._mixer_ready:
            print("[voice] mixer not ready in playback")
            return
        fd, path = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)
        try:
            communicate = edge_tts.Communicate(
                text=text,
                voice=self.voice,
                pitch=self.pitch,
                rate=self.rate,
                
            )
            await communicate.save(path)
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                await asyncio.sleep(0.1)
        except Exception as exc:
            print(f"[voice] playback error: {exc}")
            return
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
