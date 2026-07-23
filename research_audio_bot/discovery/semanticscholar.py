from __future__ import annotations

from typing import Any, Optional

import httpx

from research_audio_bot.discovery.hot_score import (
    compute_hot_score,
    hot_window_start,
    parse_publication_date,
    rank_by_hot_score,
)
from research_audio_bot.models import Paper, SearchFilters

BASE_URL = "https://api.semanticscholar.org/graph/v1"
PAPER_FIELDS = (
    "paperId,title,abstract,year,citationCount,influentialCitationCount,"
    "authors,venue,fieldsOfStudy,url,isOpenAccess,openAccessPdf,publicationDate"
)


class SemanticScholarError(RuntimeError):
    pass


class SemanticScholarClient:
    def __init__(self, api_key: str = "", timeout: float = 30.0) -> None:
        headers = {"User-Agent": "ResearchAudioBot/0.1 (personal)"}
        if api_key:
            headers["x-api-key"] = api_key
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers=headers,
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "SemanticScholarClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def search(self, filters: SearchFilters) -> list[Paper]:
        query = (filters.query or "").strip()
        if not query:
            raise SemanticScholarError("Enter a search query.")

        if filters.sort == "hot":
            return self._search_hot(filters)

        fetch_limit = filters.limit
        if filters.sort == "citationCount":
            fetch_limit = min(max(filters.limit * 4, 40), 100)
        else:
            fetch_limit = min(max(filters.limit, 1), 100)

        params: dict[str, Any] = {
            "query": query,
            "limit": fetch_limit,
            "fields": PAPER_FIELDS,
        }

        year_from = filters.year_from
        year_to = filters.year_to
        if year_from and year_to:
            params["year"] = f"{year_from}-{year_to}"
        elif year_from:
            params["year"] = f"{year_from}-"
        elif year_to:
            params["year"] = f"-{year_to}"

        if filters.fields_of_study:
            params["fieldsOfStudy"] = ",".join(filters.fields_of_study)

        if filters.open_access_only:
            params["openAccessPdf"] = ""

        data = self._get("/paper/search", params)
        raw_papers = data.get("data") or data.get("papers") or []
        papers = [self._to_paper(item) for item in raw_papers if item.get("paperId")]

        if filters.min_citations > 0:
            papers = [p for p in papers if p.citation_count >= filters.min_citations]

        if filters.open_access_only:
            papers = [p for p in papers if p.is_open_access or p.open_access_pdf_url]

        if filters.sort == "citationCount":
            papers.sort(
                key=lambda p: (p.citation_count, p.influential_citation_count),
                reverse=True,
            )

        return papers[: filters.limit]

    def _search_hot(self, filters: SearchFilters) -> list[Paper]:
        """Coarse hot ranking: recent years + age-normalized citation score."""
        start = hot_window_start()
        year_from = start.year

        params: dict[str, Any] = {
            "query": (filters.query or "").strip(),
            "limit": min(max(filters.limit * 4, 50), 100),
            "fields": PAPER_FIELDS,
            "year": f"{year_from}-",
        }
        if filters.fields_of_study:
            params["fieldsOfStudy"] = ",".join(filters.fields_of_study)
        if filters.open_access_only:
            params["openAccessPdf"] = ""

        data = self._get("/paper/search", params)
        raw_papers = data.get("data") or data.get("papers") or []
        papers: list[Paper] = []
        for item in raw_papers:
            if not item.get("paperId"):
                continue
            paper = self._to_paper(item)
            pub = parse_publication_date(paper.publication_date, year=paper.year)
            # Drop papers older than the hot window when we have a precise date
            if pub is not None and pub < hot_window_start():
                continue
            paper.hot_score = compute_hot_score(
                publication_date=pub,
                cited_by_count=paper.citation_count,
                counts_by_year=None,
            )
            papers.append(paper)

        if filters.min_citations > 0:
            papers = [p for p in papers if p.citation_count >= filters.min_citations]
        if filters.open_access_only:
            papers = [p for p in papers if p.is_open_access or p.open_access_pdf_url]

        return rank_by_hot_score(papers)[: filters.limit]

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        import time

        last_error: Optional[Exception] = None
        for attempt in range(3):
            try:
                response = self._client.get(path, params=params)
            except httpx.HTTPError as exc:
                raise SemanticScholarError(
                    f"Network error talking to Semantic Scholar: {exc}"
                ) from exc

            if response.status_code == 429:
                last_error = SemanticScholarError(
                    "Semantic Scholar rate limit hit. Wait a minute or add a free API key."
                )
                time.sleep(1.5 * (attempt + 1))
                continue
            if response.status_code >= 400:
                detail = response.text[:300]
                raise SemanticScholarError(
                    f"Semantic Scholar error {response.status_code}: {detail}"
                )
            return response.json()

        assert last_error is not None
        raise last_error

    @staticmethod
    def _to_paper(item: dict[str, Any]) -> Paper:
        authors = []
        for author in item.get("authors") or []:
            name = author.get("name")
            if name:
                authors.append(name)

        oa_pdf = item.get("openAccessPdf") or {}
        pdf_url: Optional[str] = oa_pdf.get("url") if isinstance(oa_pdf, dict) else None
        pub_date = item.get("publicationDate")

        return Paper(
            paper_id=item["paperId"],
            title=(item.get("title") or "Untitled").strip(),
            abstract=item.get("abstract"),
            year=item.get("year"),
            publication_date=str(pub_date) if pub_date else None,
            citation_count=int(item.get("citationCount") or 0),
            influential_citation_count=int(item.get("influentialCitationCount") or 0),
            authors=authors,
            venue=item.get("venue"),
            fields_of_study=[f for f in (item.get("fieldsOfStudy") or []) if f],
            url=item.get("url"),
            open_access_pdf_url=pdf_url,
            is_open_access=bool(item.get("isOpenAccess") or pdf_url),
        )
