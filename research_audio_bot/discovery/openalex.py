from __future__ import annotations

from typing import Any, Optional

import httpx

from research_audio_bot.models import Paper, SearchFilters

BASE_URL = "https://api.openalex.org"

# Rough map from our UI fields to OpenAlex topic/concept search hints
FIELD_HINTS: dict[str, str] = {
    "Computer Science": "computer science",
    "Medicine": "medicine",
    "Biology": "biology",
    "Physics": "physics",
    "Mathematics": "mathematics",
    "Chemistry": "chemistry",
    "Engineering": "engineering",
    "Psychology": "psychology",
    "Economics": "economics",
    "Materials Science": "materials science",
    "Environmental Science": "environmental science",
    "Neuroscience": "neuroscience",
}


class OpenAlexError(RuntimeError):
    pass


class OpenAlexClient:
    """Primary paper discovery via OpenAlex (free API key, generous daily budget)."""

    def __init__(
        self,
        api_key: str = "",
        mailto: str = "research-audio-bot@localhost",
        timeout: float = 30.0,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._mailto = mailto
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers={"User-Agent": f"ResearchAudioBot/0.1 (mailto:{mailto})"},
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "OpenAlexClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def search(self, filters: SearchFilters) -> list[Paper]:
        query = (filters.query or "").strip()
        if not query:
            raise OpenAlexError("Enter a search query.")

        # Enrich query with field hint when selected
        search_q = query
        if filters.fields_of_study:
            hint = FIELD_HINTS.get(filters.fields_of_study[0], filters.fields_of_study[0])
            search_q = f"{query} {hint}"

        filter_parts: list[str] = ["type:article"]
        if filters.year_from and filters.year_to:
            filter_parts.append(f"from_publication_date:{filters.year_from}-01-01")
            filter_parts.append(f"to_publication_date:{filters.year_to}-12-31")
        elif filters.year_from:
            filter_parts.append(f"from_publication_date:{filters.year_from}-01-01")
        elif filters.year_to:
            filter_parts.append(f"to_publication_date:{filters.year_to}-12-31")

        if filters.min_citations > 0:
            filter_parts.append(f"cited_by_count:>{filters.min_citations - 1}")

        if filters.open_access_only:
            filter_parts.append("is_oa:true")
            filter_parts.append("has_oa_accepted_or_published_version:true")

        params: dict[str, Any] = {
            "search": search_q,
            "filter": ",".join(filter_parts),
            "per_page": min(max(filters.limit, 1), 50),
            "mailto": self._mailto,
        }
        if self._api_key:
            params["api_key"] = self._api_key

        # cited_by_count sorts “popular”; relevance is OpenAlex default relevance
        if filters.sort == "citationCount":
            params["sort"] = "cited_by_count:desc"
        else:
            params["sort"] = "relevance_score:desc"

        data = self._get("/works", params)
        results = data.get("results") or []
        papers = [self._to_paper(item) for item in results]

        if filters.min_citations > 0:
            papers = [p for p in papers if p.citation_count >= filters.min_citations]

        return papers[: filters.limit]

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise OpenAlexError(f"Network error talking to OpenAlex: {exc}") from exc

        if response.status_code == 429:
            raise OpenAlexError(
                "OpenAlex daily free budget hit. Wait until reset, or add/check your free API key "
                "at https://openalex.org/settings/api"
            )
        if response.status_code == 401:
            raise OpenAlexError(
                "OpenAlex rejected the API key. Get a free key at https://openalex.org/settings/api"
            )
        if response.status_code >= 400:
            raise OpenAlexError(
                f"OpenAlex error {response.status_code}: {response.text[:300]}"
            )
        return response.json()

    @staticmethod
    def _to_paper(item: dict[str, Any]) -> Paper:
        openalex_id = str(item.get("id") or "")
        paper_id = openalex_id.rsplit("/", 1)[-1] if openalex_id else ""

        authorships = item.get("authorships") or []
        authors: list[str] = []
        for authorship in authorships:
            author = authorship.get("author") or {}
            name = author.get("display_name")
            if name:
                authors.append(name)

        abstract = _reconstruct_abstract(item.get("abstract_inverted_index"))
        primary = item.get("primary_location") or {}
        source = primary.get("source") or {}
        venue = source.get("display_name")

        oa = item.get("open_access") or {}
        pdf_url: Optional[str] = oa.get("oa_url") or primary.get("pdf_url")
        landing = primary.get("landing_page_url") or item.get("doi") or openalex_id

        year = item.get("publication_year")
        topics = item.get("topics") or []
        fields = []
        for topic in topics[:3]:
            name = topic.get("display_name")
            if name:
                fields.append(name)

        return Paper(
            paper_id=paper_id or openalex_id,
            title=(item.get("display_name") or "Untitled").strip(),
            abstract=abstract,
            year=int(year) if year else None,
            citation_count=int(item.get("cited_by_count") or 0),
            influential_citation_count=0,
            authors=authors,
            venue=venue,
            fields_of_study=fields,
            url=landing,
            open_access_pdf_url=pdf_url,
            is_open_access=bool(oa.get("is_oa") or pdf_url),
        )


def _reconstruct_abstract(inverted: Any) -> Optional[str]:
    """OpenAlex stores abstracts as inverted indexes; rebuild plain text."""
    if not inverted or not isinstance(inverted, dict):
        return None
    try:
        max_pos = max(pos for positions in inverted.values() for pos in positions)
        words = [""] * (max_pos + 1)
        for word, positions in inverted.items():
            for pos in positions:
                words[pos] = word
        text = " ".join(words).strip()
        return text or None
    except Exception:
        return None
