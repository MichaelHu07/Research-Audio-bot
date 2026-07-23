from __future__ import annotations

from research_audio_bot.models import IngestedText, SummaryResult, Verbosity
from research_audio_bot.storage import cache_summary, load_cached_summary
from research_audio_bot.summarize.prompts import build_summary_prompt


class SummarizeError(RuntimeError):
    pass


def summarize_paper(
    ingested: IngestedText,
    *,
    api_key: str,
    language: str,
    verbosity: Verbosity,
    model: str = "gemini-2.0-flash",
    use_cache: bool = True,
) -> SummaryResult:
    if not api_key.strip():
        raise SummarizeError(
            "Gemini API key missing. Add GEMINI_API_KEY in Settings or .env "
            "(free key: https://aistudio.google.com/apikey)."
        )

    if use_cache:
        cached = load_cached_summary(
            ingested.paper_id, language, verbosity.value, ingested.source
        )
        if cached and cached.get("summary"):
            return SummaryResult(
                paper_id=cached["paper_id"],
                title=cached["title"],
                summary=cached["summary"],
                language=cached["language"],
                verbosity=Verbosity(cached["verbosity"]),
                source=cached["source"],
            )

    prompt = build_summary_prompt(
        title=ingested.title,
        source_label=ingested.source,
        source_text=ingested.text,
        language=language,
        verbosity=verbosity,
    )

    text = _call_gemini(api_key=api_key, model=model, prompt=prompt)
    result = SummaryResult(
        paper_id=ingested.paper_id,
        title=ingested.title,
        summary=text.strip(),
        language=language,
        verbosity=verbosity,
        source=ingested.source,
    )
    cache_summary(
        {
            "paper_id": result.paper_id,
            "title": result.title,
            "summary": result.summary,
            "language": result.language,
            "verbosity": result.verbosity.value,
            "source": result.source,
        }
    )
    return result


def _call_gemini(*, api_key: str, model: str, prompt: str) -> str:
    try:
        from google import genai
    except ImportError as exc:
        raise SummarizeError(
            "google-genai package not installed. Run: pip install -r requirements.txt"
        ) from exc

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model, contents=prompt)
    except Exception as exc:
        raise SummarizeError(f"Gemini request failed: {exc}") from exc

    text = getattr(response, "text", None)
    if not text:
        raise SummarizeError("Gemini returned an empty response.")
    return text