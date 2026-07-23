from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class Verbosity(str, Enum):
    HIGH_LEVEL = "high_level"
    STANDARD = "standard"
    DEEP_DIVE = "deep_dive"


VERBOSITY_LABELS = {
    Verbosity.HIGH_LEVEL: "High-level (~3–5 min)",
    Verbosity.STANDARD: "Standard (~8–12 min)",
    Verbosity.DEEP_DIVE: "Deep dive (~15–25 min)",
}


@dataclass
class Paper:
    paper_id: str
    title: str
    abstract: Optional[str] = None
    year: Optional[int] = None
    publication_date: Optional[str] = None
    citation_count: int = 0
    influential_citation_count: int = 0
    authors: list[str] = field(default_factory=list)
    venue: Optional[str] = None
    fields_of_study: list[str] = field(default_factory=list)
    url: Optional[str] = None
    open_access_pdf_url: Optional[str] = None
    is_open_access: bool = False
    hot_score: Optional[float] = None
    counts_by_year: list[dict] = field(default_factory=list)

    @property
    def author_line(self) -> str:
        if not self.authors:
            return "Unknown authors"
        if len(self.authors) <= 3:
            return ", ".join(self.authors)
        return f"{', '.join(self.authors[:3])} et al."

    @property
    def display_meta(self) -> str:
        bits = []
        if self.publication_date:
            bits.append(self.publication_date[:10])
        elif self.year:
            bits.append(str(self.year))
        bits.append(f"{self.citation_count} cites")
        if self.hot_score is not None:
            bits.append(f"Hot {self.hot_score:.2f}")
        if self.is_open_access:
            bits.append("OA")
        if self.venue:
            bits.append(self.venue)
        return " · ".join(bits)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Paper":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class SearchFilters:
    query: str = ""
    year_from: Optional[int] = None
    year_to: Optional[int] = None
    fields_of_study: list[str] = field(default_factory=list)
    min_citations: int = 0
    open_access_only: bool = False
    limit: int = 20
    sort: str = "citationCount"  # citationCount | relevance | hot


@dataclass
class IngestedText:
    paper_id: str
    title: str
    text: str
    source: str  # "full_text" | "abstract"
    char_count: int = 0

    def __post_init__(self) -> None:
        self.char_count = len(self.text)


@dataclass
class SummaryResult:
    paper_id: str
    title: str
    summary: str
    language: str
    verbosity: Verbosity
    source: str


@dataclass
class AudioResult:
    paper_id: str
    audio_path: str
    voice: str
    rate: str
    language: str