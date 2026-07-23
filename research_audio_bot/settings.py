from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from research_audio_bot.models import Verbosity

APP_DIR = Path.home() / ".research-audio-bot"
CACHE_DIR = APP_DIR / "cache"
OUTPUT_DIR = APP_DIR / "outputs"
SETTINGS_PATH = APP_DIR / "settings.json"

# Common summary languages with a default edge-tts voice
LANGUAGE_VOICES: dict[str, str] = {
    "English": "en-US-JennyNeural",
    "Spanish": "es-ES-ElviraNeural",
    "French": "fr-FR-DeniseNeural",
    "German": "de-DE-KatjaNeural",
    "Portuguese": "pt-BR-FranciscaNeural",
    "Italian": "it-IT-ElsaNeural",
    "Japanese": "ja-JP-NanamiNeural",
    "Chinese (Mandarin)": "zh-CN-XiaoxiaoNeural",
    "Korean": "ko-KR-SunHiNeural",
    "Hindi": "hi-IN-SwaraNeural",
}

FIELDS_OF_STUDY = [
    "Computer Science",
    "Medicine",
    "Biology",
    "Physics",
    "Mathematics",
    "Chemistry",
    "Engineering",
    "Psychology",
    "Economics",
    "Materials Science",
    "Environmental Science",
    "Neuroscience",
]


@dataclass
class AppSettings:
    gemini_api_key: str = ""
    openalex_api_key: str = ""
    semantic_scholar_api_key: str = ""  # optional fallback
    unpaywall_email: str = "research-audio-bot@localhost"
    gemini_model: str = "gemini-3.6-flash"
    language: str = "English"
    voice: str = "en-US-JennyNeural"
    verbosity: str = Verbosity.STANDARD.value
    reading_speed_percent: int = 0  # edge-tts rate offset, e.g. +20 or -10
    last_query: str = "large language models"
    year_from: int = 2023
    year_to: int = 2026
    min_citations: int = 10
    open_access_only: bool = False
    fields_of_study: list[str] = field(default_factory=list)
    discovery_source: str = "openalex"  # openalex | semanticscholar

    def edge_rate(self) -> str:
        pct = self.reading_speed_percent
        if pct == 0:
            return "+0%"
        return f"{pct:+d}%"


def ensure_dirs() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _load_dotenv() -> None:
    # Project root .env (when running from repo)
    root_env = Path(__file__).resolve().parent.parent / ".env"
    if root_env.exists():
        load_dotenv(root_env)
    load_dotenv()


def load_settings() -> AppSettings:
    ensure_dirs()
    _load_dotenv()
    data: dict = {}
    if SETTINGS_PATH.exists():
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}

    settings = AppSettings(**{k: v for k, v in data.items() if k in AppSettings.__dataclass_fields__})

    # Env vars win for secrets
    if os.getenv("GEMINI_API_KEY"):
        settings.gemini_api_key = os.environ["GEMINI_API_KEY"]
    if os.getenv("OPENALEX_API_KEY"):
        settings.openalex_api_key = os.environ["OPENALEX_API_KEY"]
    if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
        settings.semantic_scholar_api_key = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
    if os.getenv("UNPAYWALL_EMAIL"):
        settings.unpaywall_email = os.environ["UNPAYWALL_EMAIL"]
    if os.getenv("GEMINI_MODEL"):
        settings.gemini_model = os.environ["GEMINI_MODEL"]

    return settings


def save_settings(settings: AppSettings) -> None:
    ensure_dirs()
    payload = asdict(settings)
    # Do not write API keys into settings.json if they came only from env —
    # still persist what user typed in the UI so the desktop app remembers them.
    SETTINGS_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")