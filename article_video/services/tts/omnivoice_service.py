from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import requests

from article_video.config import load_config
from article_video.discovery import discover_omnivoice

from .audio_postprocessor import postprocess_audio, probe_audio
from .base import TTSService
from .voice_registry import VoiceRegistry


class OmniVoiceService(TTSService):
    def __init__(self, base_url: str = "http://127.0.0.1:3900"):
        self.config = load_config()
        discovered = discover_omnivoice(self.config["omnivoice"].get("root_path", "auto"))
        self.root = Path(str(discovered.get("root") or ""))
        self.python = Path(str(discovered.get("python") or ""))
        self.base_url = base_url.rstrip("/")
        self.cache_dir = Path(self.config["storage"]["cache_root"]) / "tts"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = Path("D:/Business/AutoGenVid/OmniVoiceData")
        self.process: subprocess.Popen | None = None

    def _environment(self) -> dict[str, str]:
        env = os.environ.copy()
        cache_root = Path(self.config["storage"]["cache_root"])
        temp_dir = Path("D:/Business/AutoGenVid/.tmp")
        temp_dir.mkdir(parents=True, exist_ok=True)
        env.update(
            {
                "OMNIVOICE_DATA_DIR": str(self.data_dir),
                "OMNIVOICE_CACHE_DIR": str(self.config["omnivoice"]["cache_dir"]),
                "HF_HOME": str(self.config["omnivoice"]["cache_dir"]),
                "HF_HUB_CACHE": str(self.config["omnivoice"]["cache_dir"]),
                "TORCH_HOME": str(cache_root / "torch"),
                "XDG_CACHE_HOME": str(cache_root),
                "TMP": str(temp_dir),
                "TEMP": str(temp_dir),
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
                "CUDA_MODULE_LOADING": "LAZY",
                "OMNIVOICE_PORT": "3900",
            }
        )
        return env

    def health(self) -> dict:
        try:
            response = requests.get(f"{self.base_url}/health", timeout=4)
            return {
                "ok": response.status_code == 200,
                "status_code": response.status_code,
                "detail": response.json() if response.headers.get("content-type", "").startswith("application/json") else response.text[:200],
                "root": str(self.root),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc), "root": str(self.root)}

    def ensure_backend(self, timeout: int = 90) -> dict:
        current = self.health()
        if current["ok"]:
            return current
        if not self.python.exists() or not (self.root / "backend" / "main.py").exists():
            raise RuntimeError("Không tìm thấy entrypoint hoặc Python của OmniVoice ở ổ D")
        log_dir = self.data_dir / "integration_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = (log_dir / "backend.log").open("ab")
        self.process = subprocess.Popen(
            [str(self.python), str(self.root / "backend" / "main.py")],
            cwd=str(self.root),
            env=self._environment(),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        deadline = time.time() + timeout
        while time.time() < deadline:
            status = self.health()
            if status["ok"]:
                return status
            if self.process.poll() is not None:
                raise RuntimeError(
                    f"OmniVoice backend dừng với mã {self.process.returncode}; xem {log_file.name}"
                )
            time.sleep(2)
        raise TimeoutError(f"OmniVoice chưa sẵn sàng sau {timeout} giây; xem {log_file.name}")

    def list_voices(self) -> list[dict]:
        try:
            self.ensure_backend(timeout=20)
            response = requests.get(f"{self.base_url}/v1/audio/voices", timeout=15)
            response.raise_for_status()
            return response.json().get("voices", [])
        except Exception:
            return VoiceRegistry(self.data_dir).list_profiles()

    def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_id: str = "default",
        language: str = "vi",
        seed: int = 20260731,
    ) -> dict:
        clean_text = " ".join(text.split())
        if not clean_text:
            raise ValueError("Không có nội dung để tạo voice")
        words = re.findall(r"\b[\wÀ-ỹ'-]+\b", clean_text, re.UNICODE)
        words_per_second = 3.0 if language.startswith("vi") else 2.85
        punctuation_pause = 0.12 * len(re.findall(r"[,;:.!?]", clean_text))
        target_duration = max(
            1.35,
            min(9.0, len(words) / words_per_second + 0.25 + punctuation_pause),
        )
        digest = hashlib.sha256(
            f"{clean_text}|{voice_id}|{language}|{seed}|duration-v3".encode("utf-8")
        ).hexdigest()
        cached = self.cache_dir / f"{digest}.wav"
        if cached.exists():
            probe = probe_audio(cached)
            if float(probe["duration"]) >= target_duration * 0.5:
                output_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(cached, output_path)
                return {**probe, "cached": True, "voice_id": voice_id, "seed": seed}
            cached.unlink(missing_ok=True)
        self.ensure_backend()
        raw = self.cache_dir / f"{digest}.raw.wav"
        payload = {
            "text": clean_text,
            "speed": 1.0,
            "language": "vi" if language.startswith("vi") else "en",
            "duration": round(target_duration, 3),
            "seed": seed,
            "denoise": True,
            "num_step": 16,
            "guidance_scale": 2.0,
            "postprocess_output": True,
            "effect_preset": "broadcast",
        }
        if voice_id and voice_id != "default":
            payload["profile_id"] = voice_id
        last_error = ""
        for attempt in range(2):
            try:
                response = requests.post(
                    f"{self.base_url}/generate",
                    data=payload,
                    timeout=(15, 900),
                )
                if response.status_code != 200:
                    try:
                        detail = response.json().get("detail")
                    except Exception:
                        detail = response.text[:500]
                    raise RuntimeError(f"OmniVoice HTTP {response.status_code}: {detail}")
                if len(response.content) < 128:
                    raise RuntimeError("No audio was received: OmniVoice trả về dữ liệu rỗng")
                raw.write_bytes(response.content)
                probe_audio(raw)
                result = postprocess_audio(raw, cached)
                if float(result["duration"]) < target_duration * 0.5:
                    cached.unlink(missing_ok=True)
                    raise RuntimeError(
                        "No audio was received: thời lượng voice ngắn bất thường "
                        f"({result['duration']:.2f}s, cần khoảng {target_duration:.2f}s)"
                    )
                output_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(cached, output_path)
                raw.unlink(missing_ok=True)
                return {**result, "cached": False, "voice_id": voice_id, "seed": seed}
            except Exception as exc:
                last_error = str(exc)
                raw.unlink(missing_ok=True)
                if attempt == 0:
                    time.sleep(2)
        raise RuntimeError(f"Không tạo được audio sau 2 lần thử: {last_error}")
