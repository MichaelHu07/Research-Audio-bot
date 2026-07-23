from __future__ import annotations

from research_audio_bot.models import Verbosity

VERBOSITY_GUIDANCE = {
    Verbosity.HIGH_LEVEL: (
        "Target spoken length about 3–5 minutes (~500–800 words). "
        "Focus on the big idea, why it matters, and the main takeaway. "
        "Skip detailed methods and equations."
    ),
    Verbosity.STANDARD: (
        "Target spoken length about 8–12 minutes (~1200–1800 words). "
        "Cover motivation, approach, key results, and limitations at a "
        "clear technical-but-accessible level."
    ),
    Verbosity.DEEP_DIVE: (
        "Target spoken length about 15–25 minutes (~2500–4000 words). "
        "Include motivation, related context, methods, experiments, "
        "quantitative findings, limitations, and implications. "
        "Still write for listening — no bullet lists or dense tables."
    ),
}


def build_summary_prompt(
    *,
    title: str,
    source_label: str,
    source_text: str,
    language: str,
    verbosity: Verbosity,
) -> str:
    guidance = VERBOSITY_GUIDANCE[verbosity]
    coverage_note = (
        "You only have the abstract (full paper not open access). "
        "Be honest about uncertainty and do not invent methods or numbers."
        if source_label == "abstract"
        else "You have extracted open-access paper text. Prefer evidence from the text."
    )

    return f"""You are an expert science communicator writing a spoken audiobook-style narration
of a research paper summary. The listener will hear this via text-to-speech.

Write the entire narration in {language}.

Paper title: {title}
Source coverage: {source_label}
{coverage_note}

Length / depth guidance:
{guidance}

Style rules:
- Write continuous spoken prose suitable for narration (complete sentences).
- Do NOT use markdown, bullet points, headings, URLs, or citation brackets.
- Do NOT say "in this summary" or "as an AI".
- Start with a brief hook naming the paper topic, then cover:
  context and motivation, what the authors did, what they found,
  important caveats, and a closing takeaway.
- If information is missing from the source text, say so briefly instead of guessing.

Source text:
---
{source_text}
---
"""