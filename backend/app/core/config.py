from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# 加载 .env 文件，必须在读取 os.getenv() 之前执行
load_dotenv(Path(__file__).resolve().parents[2] / ".env")


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
REFERENCE_DIR = DATA_DIR / "uploads" / "reference"
SUBMISSION_DIR = DATA_DIR / "uploads" / "submissions"
DB_PATH = DATA_DIR / "app.db"
RUNTIME_SETTINGS_PATH = DATA_DIR / "runtime_settings.json"

SUPPORTED_LLM_PROVIDERS = {"mock", "openai-compatible"}


def _load_extra_headers(raw_value: str) -> dict[str, str]:
    if not raw_value.strip():
        return {}
    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(key): str(value) for key, value in parsed.items()}


def _normalize_extra_headers(raw_value: Any) -> dict[str, str]:
    if isinstance(raw_value, dict):
        return {str(key): str(value) for key, value in raw_value.items()}
    if isinstance(raw_value, str):
        return _load_extra_headers(raw_value)
    return {}


def _to_float(raw_value: Any, default: float) -> float:
    try:
        return float(raw_value)
    except (TypeError, ValueError):
        return default


@dataclass(slots=True)
class Settings:
    app_name: str = "代码作业自动批阅系统"
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"
    db_path: Path = Path(os.getenv("DB_PATH", str(DB_PATH)))
    reference_dir: Path = Path(os.getenv("REFERENCE_DIR", str(REFERENCE_DIR)))
    submission_dir: Path = Path(os.getenv("SUBMISSION_DIR", str(SUBMISSION_DIR)))
    runtime_settings_path: Path = Path(os.getenv("RUNTIME_SETTINGS_PATH", str(RUNTIME_SETTINGS_PATH)))
    allowed_origin: str = os.getenv("ALLOWED_ORIGIN", "http://localhost:5173")
    llm_provider: str = os.getenv("LLM_PROVIDER", "mock")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")
    llm_api_path: str = os.getenv("LLM_API_PATH", "/chat/completions")
    llm_model: str = os.getenv("LLM_MODEL", "")
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
    llm_temperature: float = float(os.getenv("LLM_TEMPERATURE", "0.2"))
    llm_extra_headers: dict[str, str] = field(default_factory=lambda: _load_extra_headers(os.getenv("LLM_EXTRA_HEADERS", "")))
    max_upload_size: int = int(os.getenv("MAX_UPLOAD_SIZE", str(1024 * 1024)))
    grading_concurrency: int = int(os.getenv("GRADING_CONCURRENCY", "3"))

    def __post_init__(self) -> None:
        self.load_runtime_overrides()

    def resolve_llm_settings(self, payload: dict[str, Any], preserve_existing_secret: bool = True) -> dict[str, Any]:
        provider = str(payload.get("provider", payload.get("llm_provider", self.llm_provider))).strip() or "mock"
        if provider not in SUPPORTED_LLM_PROVIDERS:
            raise ValueError(f"不支持的模型提供方：{provider}")

        preserved_api_key = self.llm_api_key if preserve_existing_secret else ""
        clear_api_key = bool(payload.get("clear_api_key", False))
        api_key_value = payload.get("api_key", payload.get("llm_api_key"))
        if clear_api_key:
            api_key = ""
        elif api_key_value is None:
            api_key = preserved_api_key
        else:
            api_key = str(api_key_value).strip() or preserved_api_key

        return {
            "llm_provider": provider,
            "llm_api_key": api_key,
            "llm_base_url": str(payload.get("base_url", payload.get("llm_base_url", self.llm_base_url))).strip(),
            "llm_api_path": str(payload.get("api_path", payload.get("llm_api_path", self.llm_api_path))).strip() or "/chat/completions",
            "llm_model": str(payload.get("model_name", payload.get("llm_model", self.llm_model))).strip(),
            "llm_timeout_seconds": max(1.0, _to_float(payload.get("timeout_seconds", payload.get("llm_timeout_seconds", self.llm_timeout_seconds)), self.llm_timeout_seconds)),
            "llm_temperature": min(2.0, max(0.0, _to_float(payload.get("temperature", payload.get("llm_temperature", self.llm_temperature)), self.llm_temperature))),
            "llm_extra_headers": _normalize_extra_headers(payload.get("extra_headers", payload.get("llm_extra_headers", self.llm_extra_headers))),
        }

    def apply_llm_settings(self, payload: dict[str, Any], persist: bool = False) -> dict[str, Any]:
        resolved = self.resolve_llm_settings(payload)
        self.llm_provider = resolved["llm_provider"]
        self.llm_api_key = resolved["llm_api_key"]
        self.llm_base_url = resolved["llm_base_url"]
        self.llm_api_path = resolved["llm_api_path"]
        self.llm_model = resolved["llm_model"]
        self.llm_timeout_seconds = resolved["llm_timeout_seconds"]
        self.llm_temperature = resolved["llm_temperature"]
        self.llm_extra_headers = resolved["llm_extra_headers"]
        if persist:
            self.save_runtime_overrides()
        return resolved

    def get_llm_settings(self, include_secret: bool = False) -> dict[str, Any]:
        payload = {
            "provider": self.llm_provider,
            "base_url": self.llm_base_url,
            "api_path": self.llm_api_path,
            "model_name": self.llm_model,
            "timeout_seconds": self.llm_timeout_seconds,
            "temperature": self.llm_temperature,
            "extra_headers": self.llm_extra_headers,
            "api_key_configured": bool(self.llm_api_key),
            "api_key_masked": self.mask_api_key(),
        }
        if include_secret:
            payload["api_key"] = self.llm_api_key
        return payload

    def mask_api_key(self) -> str:
        if not self.llm_api_key:
            return ""
        if len(self.llm_api_key) <= 8:
            return "*" * len(self.llm_api_key)
        return f"{self.llm_api_key[:4]}{'*' * (len(self.llm_api_key) - 8)}{self.llm_api_key[-4:]}"

    def load_runtime_overrides(self) -> None:
        if not self.runtime_settings_path.exists():
            return
        try:
            payload = json.loads(self.runtime_settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict):
            return
        try:
            self.apply_llm_settings(payload, persist=False)
        except ValueError:
            return

    def save_runtime_overrides(self) -> None:
        ensure_runtime_dirs()
        self.runtime_settings_path.parent.mkdir(parents=True, exist_ok=True)
        payload = self.resolve_llm_settings({}, preserve_existing_secret=True)
        self.runtime_settings_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


settings = Settings()


def ensure_runtime_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    settings.reference_dir.mkdir(parents=True, exist_ok=True)
    settings.submission_dir.mkdir(parents=True, exist_ok=True)
    settings.runtime_settings_path.parent.mkdir(parents=True, exist_ok=True)
