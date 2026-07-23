from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Optional

from research_audio_bot.settings import CACHE_DIR, OUTPUT_DIR, ensure_dirs


def _safe_slug(text: str, max_len: int = 60) -> str:
    slug = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    slug = re.sub(r"[-\s]+", "-", slug).strip("-").lower()
    return (slug or "paper")[:max_len]


def paper_cache_path(paper_id: str) -> Path:
    ensure_dirs()
    digest = hashlib.sha1(paper_id.encode("utf-8")).hexdigest()[:16]
    return CACHE_DIR / f"paper_{digest}.json"


def summary_cache_path(paper_id: str, language: str, verbosity: str, source: str) -> Path:
    ensure_dirs()
    key = f"{paper_id}|{language}|{verbosity}|{source}"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:20]
    return CACHE_DIR / f"summary_{digest}.json"


def audio_output_path(paper_id: str, title: str, language: str, rate: str) -> Path:
    ensure_dirs()
    digest = hashlib.sha1(f"{paper_id}|{language}|{rate}".encode("utf-8")).hexdigest()[:10]
    return OUTPUT_DIR / f"{_safe_slug(title)}_{digest}.mp3"


def save_json(path: Path, data: dict) -> None:
    ensure_dirs()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_json(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def cache_paper(paper_dict: dict) -> None:
    paper_id = paper_dict.get("paper_id")
    if not paper_id:
        return
    save_json(paper_cache_path(paper_id), paper_dict)


def load_cached_paper(paper_id: str) -> Optional[dict]:
    return load_json(paper_cache_path(paper_id))


def cache_summary(result_dict: dict) -> Path:
    path = summary_cache_path(
        result_dict["paper_id"],
        result_dict["language"],
        result_dict["verbosity"],
        result_dict["source"],
    )
    save_json(path, result_dict)
    return path


def load_cached_summary(
    paper_id: str, language: str, verbosity: str, source: str
) -> Optional[dict]:
    return load_json(summary_cache_path(paper_id, language, verbosity, source))