from __future__ import annotations

import asyncio
from pathlib import Path

from research_audio_bot.models import AudioResult, SummaryResult
from research_audio_bot.storage import audio_output_path


class TTSError(RuntimeError):
    pass


def synthesize(
    summary: SummaryResult,
    *,
    voice: str,
    rate: str = "+0%",
) -> AudioResult:
    out = audio_output_path(summary.paper_id, summary.title, summary.language, rate)
    if out.exists() and out.stat().st_size > 1000:
        return AudioResult(
            paper_id=summary.paper_id,
            audio_path=str(out),
            voice=voice,
            rate=rate,
            language=summary.language,
        )

    try:
        asyncio.run(_edge_save(summary.summary, voice=voice, rate=rate, out_path=out))
    except RuntimeError:
        # Nested event loop (e.g. some UI frameworks) — use a fresh loop
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(
                _edge_save(summary.summary, voice=voice, rate=rate, out_path=out)
            )
        finally:
            loop.close()
    except Exception as exc:
        raise TTSError(f"Text-to-speech failed: {exc}") from exc

    if not out.exists() or out.stat().st_size < 100:
        raise TTSError("TTS produced an empty audio file.")

    return AudioResult(
        paper_id=summary.paper_id,
        audio_path=str(out),
        voice=voice,
        rate=rate,
        language=summary.language,
    )


async def _edge_save(text: str, *, voice: str, rate: str, out_path: Path) -> None:
    import edge_tts

    out_path.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(text, voice=voice, rate=rate)
    await communicate.save(str(out_path))