from __future__ import annotations

import io
from typing import Optional

import httpx

from research_audio_bot.models import IngestedText, Paper

MAX_CHARS = 120_000
USER_AGENT = "ResearchAudioBot/0.1 (personal; mailto:{email})"


class IngestError(RuntimeError):
    pass


def ingest_paper(paper: Paper, unpaywall_email: str = "research-audio-bot@localhost") -> IngestedText:
    """Prefer open-access full text; fall back to abstract."""
    pdf_url = paper.open_access_pdf_url

    if pdf_url:
        try:
            text = _extract_pdf_text(pdf_url, unpaywall_email)
            if len(text.strip()) > 500:
                return IngestedText(
                    paper_id=paper.paper_id,
                    title=paper.title,
                    text=_trim(text),
                    source="full_text",
                )
        except Exception:
            pass

    abstract = (paper.abstract or "").strip()
    if not abstract:
        raise IngestError(
            "No abstract or open-access PDF available for this paper. "
            "Try another paper or enable Open Access only."
        )

    header = (
        f"Title: {paper.title}\n"
        f"Authors: {paper.author_line}\n"
        f"Year: {paper.year or 'unknown'}\n\n"
        f"Abstract:\n{abstract}"
    )
    return IngestedText(
        paper_id=paper.paper_id,
        title=paper.title,
        text=header,
        source="abstract",
    )


def _extract_pdf_text(url: str, email: str) -> str:
    headers = {"User-Agent": USER_AGENT.format(email=email)}
    with httpx.Client(headers=headers, timeout=60.0, follow_redirects=True) as client:
        response = client.get(url)
        if response.status_code >= 400:
            raise IngestError(f"Failed to download PDF ({response.status_code})")
        if not response.content[:5].startswith(b"%PDF"):
            content_type = response.headers.get("content-type", "")
            if "pdf" not in content_type.lower():
                raise IngestError("Downloaded file does not look like a PDF")
        return _pdf_bytes_to_text(response.content)


def _pdf_bytes_to_text(data: bytes) -> str:
    import fitz  # pymupdf

    parts: list[str] = []
    with fitz.open(stream=io.BytesIO(data), filetype="pdf") as doc:
        for page in doc:
            parts.append(page.get_text("text"))
            if sum(len(p) for p in parts) > MAX_CHARS:
                break
    return "\n".join(parts)


def _trim(text: str) -> str:
    text = text.strip()
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS] + "\n\n[Text truncated for summarization length limits.]"