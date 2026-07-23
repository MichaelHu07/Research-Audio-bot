from __future__ import annotations

import os
import subprocess
import sys
import threading
from typing import Optional

import flet as ft
import flet_audio as fa

from research_audio_bot.discovery import (
    HOT_WINDOW_DAYS,
    OpenAlexClient,
    OpenAlexError,
    SemanticScholarClient,
    SemanticScholarError,
)
from research_audio_bot.ingest import IngestError, ingest_paper
from research_audio_bot.models import Paper, SearchFilters, Verbosity, VERBOSITY_LABELS
from research_audio_bot.settings import (
    FIELDS_OF_STUDY,
    LANGUAGE_VOICES,
    OUTPUT_DIR,
    AppSettings,
    ensure_dirs,
    load_settings,
    save_settings,
)
from research_audio_bot.storage import cache_paper
from research_audio_bot.summarize import SummarizeError, summarize_paper
from research_audio_bot.tts import TTSError, synthesize


def main() -> None:
    ensure_dirs()
    ft.run(build_app)


def build_app(page: ft.Page) -> None:
    page.title = "Research Audio Bot"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0
    if page.window is not None:
        page.window.width = 1180
        page.window.height = 820
        page.window.min_width = 960
        page.window.min_height = 680

    settings = load_settings()
    papers: list[Paper] = []
    selected: dict[str, Optional[Paper]] = {"paper": None}
    current_audio: dict[str, Optional[str]] = {"path": None}
    busy = {"value": False}

    status = ft.Text("Ready. Search for popular papers to begin.", size=13, color=ft.Colors.BLUE_GREY_700)
    progress = ft.ProgressBar(visible=False, color=ft.Colors.TEAL_700)

    # --- Search controls ---
    query_field = ft.TextField(
        label="Keywords",
        value=settings.last_query,
        expand=True,
        on_submit=lambda e: run_search(),
    )
    year_from = ft.TextField(label="Year from", value=str(settings.year_from), width=110)
    year_to = ft.TextField(label="Year to", value=str(settings.year_to), width=110)
    min_cites = ft.TextField(label="Min citations", value=str(settings.min_citations), width=120)
    oa_only = ft.Switch(label="Open access only", value=settings.open_access_only)
    sort_dd = ft.Dropdown(
        label="Sort",
        width=220,
        value="citationCount",
        options=[
            ft.dropdown.Option(key="citationCount", text="Most cited"),
            ft.dropdown.Option(key="relevance", text="Relevance"),
            ft.dropdown.Option(key="hot", text="Hot (trending, ~90d)"),
        ],
        on_select=lambda e: _on_sort_change(),
    )
    hot_hint = ft.Text(
        "",
        size=11,
        color=ft.Colors.TEAL_800,
        visible=False,
    )
    field_dd = ft.Dropdown(
        label="Field of study",
        width=220,
        value=settings.fields_of_study[0] if settings.fields_of_study else "",
        options=[ft.dropdown.Option(key="", text="Any field")]
        + [ft.dropdown.Option(key=f, text=f) for f in FIELDS_OF_STUDY],
    )

    results_list = ft.ListView(expand=True, spacing=6, padding=8)

    # --- Generation controls ---
    language_dd = ft.Dropdown(
        label="Language",
        width=200,
        value=settings.language,
        options=[ft.dropdown.Option(key=k, text=k) for k in LANGUAGE_VOICES],
        on_select=lambda e: _sync_voice_for_language(),
    )
    voice_dd = ft.Dropdown(
        label="Voice",
        width=260,
        value=settings.voice,
        options=[ft.dropdown.Option(key=v, text=v) for v in sorted(set(LANGUAGE_VOICES.values()))],
    )
    verbosity_dd = ft.Dropdown(
        label="Verbosity",
        width=240,
        value=settings.verbosity,
        options=[
            ft.dropdown.Option(key=v.value, text=VERBOSITY_LABELS[v]) for v in Verbosity
        ],
    )
    speed_slider = ft.Slider(
        min=-40,
        max=80,
        divisions=24,
        value=settings.reading_speed_percent,
        label="{value}%",
        width=220,
    )
    speed_label = ft.Text(f"Speed: {settings.reading_speed_percent:+d}%", size=12)

    def on_speed_change(e: ft.ControlEvent) -> None:
        speed_label.value = f"Speed: {int(speed_slider.value):+d}%"
        page.update()

    speed_slider.on_change = on_speed_change

    summary_box = ft.TextField(
        label="Generated summary (editable before TTS)",
        multiline=True,
        min_lines=10,
        max_lines=18,
        expand=True,
        text_size=13,
    )
    audio_player = fa.Audio(
        src=None,
        autoplay=False,
        volume=1.0,
        release_mode=fa.ReleaseMode.STOP,
    )
    page.services.append(audio_player)

    selected_title = ft.Text("No paper selected", weight=ft.FontWeight.BOLD, size=16)
    selected_meta = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_600)
    coverage_chip = ft.Text("", size=12, color=ft.Colors.TEAL_800)

    # --- Settings ---
    gemini_key = ft.TextField(
        label="Gemini API key",
        value=settings.gemini_api_key,
        password=True,
        can_reveal_password=True,
        expand=True,
    )
    openalex_key = ft.TextField(
        label="OpenAlex API key (recommended — free)",
        value=settings.openalex_api_key,
        password=True,
        can_reveal_password=True,
        expand=True,
    )
    s2_key = ft.TextField(
        label="Semantic Scholar API key (optional fallback)",
        value=settings.semantic_scholar_api_key,
        password=True,
        can_reveal_password=True,
        expand=True,
    )
    unpaywall_email = ft.TextField(
        label="Contact email for PDF fetches",
        value=settings.unpaywall_email,
        expand=True,
    )
    source_dd = ft.Dropdown(
        label="Paper source",
        width=280,
        value=settings.discovery_source or "openalex",
        options=[
            ft.dropdown.Option(key="openalex", text="OpenAlex (recommended)"),
            ft.dropdown.Option(key="semanticscholar", text="Semantic Scholar"),
        ],
    )

    def set_status(msg: str, *, working: bool = False) -> None:
        status.value = msg
        progress.visible = working
        page.update()

    def set_busy(flag: bool) -> None:
        busy["value"] = flag
        search_btn.disabled = flag
        generate_btn.disabled = flag
        narrate_btn.disabled = flag
        page.update()

    def _sync_voice_for_language() -> None:
        lang = language_dd.value or "English"
        if lang in LANGUAGE_VOICES:
            voice_dd.value = LANGUAGE_VOICES[lang]
            page.update()

    def _on_sort_change(_: ft.ControlEvent | None = None) -> None:
        is_hot = (sort_dd.value or "") == "hot"
        hot_hint.value = (
            f"Hot ignores Year from/to and ranks papers from the last {HOT_WINDOW_DAYS} days "
            "by citation attention relative to age."
            if is_hot
            else ""
        )
        hot_hint.visible = is_hot
        year_from.disabled = is_hot
        year_to.disabled = is_hot
        page.update()

    def persist_ui_settings() -> AppSettings:
        s = load_settings()
        s.gemini_api_key = (gemini_key.value or "").strip()
        s.openalex_api_key = (openalex_key.value or "").strip()
        s.semantic_scholar_api_key = (s2_key.value or "").strip()
        s.unpaywall_email = (unpaywall_email.value or "").strip() or s.unpaywall_email
        s.discovery_source = source_dd.value or "openalex"
        s.language = language_dd.value or "English"
        s.voice = voice_dd.value or LANGUAGE_VOICES["English"]
        s.verbosity = verbosity_dd.value or Verbosity.STANDARD.value
        s.reading_speed_percent = int(speed_slider.value)
        s.last_query = (query_field.value or "").strip()
        try:
            s.year_from = int(year_from.value)
        except (TypeError, ValueError):
            pass
        try:
            s.year_to = int(year_to.value)
        except (TypeError, ValueError):
            pass
        try:
            s.min_citations = int(min_cites.value)
        except (TypeError, ValueError):
            pass
        s.open_access_only = bool(oa_only.value)
        field = field_dd.value or ""
        s.fields_of_study = [field] if field else []
        save_settings(s)
        # Mirror into process env for this session
        if s.gemini_api_key:
            os.environ["GEMINI_API_KEY"] = s.gemini_api_key
        if s.openalex_api_key:
            os.environ["OPENALEX_API_KEY"] = s.openalex_api_key
        return s

    def select_paper(paper: Paper) -> None:
        selected["paper"] = paper
        selected_title.value = paper.title
        selected_meta.value = f"{paper.author_line}  ·  {paper.display_meta}"
        coverage_chip.value = (
            "Open-access PDF available" if paper.open_access_pdf_url else "Abstract only (unless OA found)"
        )
        cache_paper(paper.to_dict())
        # Refresh list selection styling
        rebuild_results()
        page.update()

    def rebuild_results() -> None:
        results_list.controls.clear()
        if not papers:
            results_list.controls.append(
                ft.Container(
                    content=ft.Text("No results yet. Try a search.", color=ft.Colors.BLUE_GREY_500),
                    padding=16,
                )
            )
            return
        for paper in papers:
            is_sel = selected["paper"] is not None and selected["paper"].paper_id == paper.paper_id
            tile = ft.Container(
                content=ft.Column(
                    [
                        ft.Text(paper.title, weight=ft.FontWeight.W_600, size=13),
                        ft.Text(paper.display_meta, size=11, color=ft.Colors.BLUE_GREY_600),
                        ft.Text(paper.author_line, size=11, color=ft.Colors.BLUE_GREY_500),
                    ],
                    spacing=2,
                    tight=True,
                ),
                padding=12,
                bgcolor=ft.Colors.TEAL_50 if is_sel else ft.Colors.WHITE,
                border=ft.Border.all(1, ft.Colors.TEAL_300 if is_sel else ft.Colors.BLUE_GREY_100),
                border_radius=8,
                on_click=lambda e, p=paper: select_paper(p),
            )
            results_list.controls.append(tile)

    def run_search() -> None:
        if busy["value"]:
            return

        def work() -> None:
            set_busy(True)
            try:
                s = persist_ui_settings()
                source = (s.discovery_source or "openalex").lower()
                label = "OpenAlex" if source == "openalex" else "Semantic Scholar"
                sort_mode = sort_dd.value or "citationCount"
                mode_label = "hot/trending" if sort_mode == "hot" else "papers"
                set_status(f"Searching {label} ({mode_label})…", working=True)
                filters = SearchFilters(
                    query=(query_field.value or "").strip(),
                    year_from=s.year_from,
                    year_to=s.year_to,
                    fields_of_study=s.fields_of_study,
                    min_citations=s.min_citations,
                    open_access_only=s.open_access_only,
                    limit=25,
                    sort=sort_mode,
                )
                if source == "semanticscholar":
                    with SemanticScholarClient(api_key=s.semantic_scholar_api_key) as client:
                        found = client.search(filters)
                else:
                    with OpenAlexClient(
                        api_key=s.openalex_api_key,
                        mailto=s.unpaywall_email,
                    ) as client:
                        found = client.search(filters)
                papers.clear()
                papers.extend(found)
                selected["paper"] = None
                selected_title.value = "No paper selected"
                selected_meta.value = ""
                coverage_chip.value = ""
                rebuild_results()
                suffix = " (ranked by hot score)" if sort_mode == "hot" else ""
                set_status(f"Found {len(found)} papers via {label}{suffix}.", working=False)
            except (OpenAlexError, SemanticScholarError) as exc:
                set_status(str(exc), working=False)
            except Exception as exc:
                set_status(f"Search failed: {exc}", working=False)
            finally:
                set_busy(False)

        threading.Thread(target=work, daemon=True).start()

    def run_generate() -> None:
        paper = selected["paper"]
        if not paper:
            set_status("Select a paper first.")
            return
        if busy["value"]:
            return

        def work() -> None:
            set_busy(True)
            try:
                s = persist_ui_settings()
                set_status("Fetching paper text…", working=True)
                ingested = ingest_paper(paper, unpaywall_email=s.unpaywall_email)
                coverage_chip.value = (
                    f"Using {ingested.source.replace('_', ' ')} · {ingested.char_count:,} characters"
                )
                page.update()

                set_status("Generating summary with Gemini…", working=True)
                verbosity = Verbosity(s.verbosity)
                result = summarize_paper(
                    ingested,
                    api_key=s.gemini_api_key,
                    language=s.language,
                    verbosity=verbosity,
                    model=s.gemini_model,
                )
                summary_box.value = result.summary
                set_status(
                    f"Summary ready ({result.source}, {result.verbosity.value}). "
                    "Review it, then Narrate.",
                    working=False,
                )
            except (IngestError, SummarizeError) as exc:
                set_status(str(exc), working=False)
            except Exception as exc:
                set_status(f"Generation failed: {exc}", working=False)
            finally:
                set_busy(False)

        threading.Thread(target=work, daemon=True).start()

    def run_narrate() -> None:
        paper = selected["paper"]
        text = (summary_box.value or "").strip()
        if not paper:
            set_status("Select a paper first.")
            return
        if not text:
            set_status("Generate a summary first (or paste text into the summary box).")
            return
        if busy["value"]:
            return

        def work() -> None:
            set_busy(True)
            set_status("Synthesizing audio with edge-tts…", working=True)
            try:
                s = persist_ui_settings()
                from research_audio_bot.models import SummaryResult

                summary = SummaryResult(
                    paper_id=paper.paper_id,
                    title=paper.title,
                    summary=text,
                    language=s.language,
                    verbosity=Verbosity(s.verbosity),
                    source="ui",
                )
                audio = synthesize(summary, voice=s.voice, rate=s.edge_rate())
                current_audio["path"] = audio.audio_path
                audio_player.src = audio.audio_path
                page.update()
                set_status(f"Audio ready: {audio.audio_path}", working=False)
            except TTSError as exc:
                set_status(str(exc), working=False)
            except Exception as exc:
                set_status(f"Narration failed: {exc}", working=False)
            finally:
                set_busy(False)

        threading.Thread(target=work, daemon=True).start()

    async def play_audio(_: ft.ControlEvent | None = None) -> None:
        if not current_audio["path"]:
            set_status("No audio yet — click Narrate first.")
            return
        try:
            audio_player.src = current_audio["path"]
            page.update()
            await audio_player.play()
            set_status("Playing…")
        except Exception as exc:
            # Fallback: open with the OS default player
            open_path(current_audio["path"])
            set_status(f"Opened in system player ({exc})")

    async def pause_audio(_: ft.ControlEvent | None = None) -> None:
        try:
            await audio_player.pause()
            set_status("Paused.")
        except Exception as exc:
            set_status(f"Pause failed: {exc}")

    def open_outputs(_: ft.ControlEvent | None = None) -> None:
        ensure_dirs()
        open_path(str(OUTPUT_DIR))

    def open_path(path: str) -> None:
        if sys.platform == "win32":
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        else:
            subprocess.run(["xdg-open", path], check=False)

    def save_settings_click(_: ft.ControlEvent) -> None:
        persist_ui_settings()
        set_status("Settings saved.")

    search_btn = ft.ElevatedButton("Search", icon=ft.Icons.SEARCH, on_click=lambda e: run_search())
    generate_btn = ft.ElevatedButton(
        "Generate summary",
        icon=ft.Icons.AUTO_AWESOME,
        on_click=lambda e: run_generate(),
        bgcolor=ft.Colors.TEAL_700,
        color=ft.Colors.WHITE,
    )
    narrate_btn = ft.ElevatedButton(
        "Narrate",
        icon=ft.Icons.RECORD_VOICE_OVER,
        on_click=lambda e: run_narrate(),
        bgcolor=ft.Colors.INDIGO_700,
        color=ft.Colors.WHITE,
    )

    filters_row = ft.Row(
        [year_from, year_to, min_cites, field_dd, sort_dd, oa_only, search_btn],
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        wrap=True,
    )

    search_panel = ft.Container(
        content=ft.Column(
            [
                ft.Text("Find popular papers", size=18, weight=ft.FontWeight.BOLD),
                ft.Row([query_field], spacing=8),
                filters_row,
                hot_hint,
                ft.Container(
                    content=results_list,
                    expand=True,
                    border=ft.Border.all(1, ft.Colors.BLUE_GREY_100),
                    border_radius=8,
                    bgcolor=ft.Colors.GREY_50,
                ),
            ],
            expand=True,
            spacing=10,
        ),
        padding=16,
        expand=True,
    )

    listen_panel = ft.Container(
        content=ft.Column(
            [
                ft.Text("Summary & audiobook", size=18, weight=ft.FontWeight.BOLD),
                selected_title,
                selected_meta,
                coverage_chip,
                ft.Row(
                    [
                        language_dd,
                        voice_dd,
                        verbosity_dd,
                        ft.Column([speed_label, speed_slider], spacing=0, tight=True),
                    ],
                    wrap=True,
                    spacing=10,
                ),
                ft.Row([generate_btn, narrate_btn], spacing=10),
                summary_box,
                ft.Row(
                    [
                        ft.OutlinedButton("Play", icon=ft.Icons.PLAY_ARROW, on_click=play_audio),
                        ft.OutlinedButton("Pause", icon=ft.Icons.PAUSE, on_click=pause_audio),
                        ft.OutlinedButton("Open outputs folder", icon=ft.Icons.FOLDER_OPEN, on_click=open_outputs),
                    ],
                    spacing=8,
                ),
            ],
            expand=True,
            spacing=10,
        ),
        padding=16,
        expand=True,
    )

    settings_panel = ft.Container(
        content=ft.Column(
            [
                ft.Text("Settings", size=18, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Gemini: free Flash-tier key from aistudio.google.com/apikey "
                    "(~1 audiobook/day is fine). Model default: gemini-3.6-flash.\n"
                    "OpenAlex: free key in ~30s at openalex.org/settings/api "
                    "(~1,000 searches/day). Prefer this over Semantic Scholar.",
                    size=12,
                    color=ft.Colors.BLUE_GREY_600,
                ),
                gemini_key,
                openalex_key,
                source_dd,
                s2_key,
                unpaywall_email,
                ft.ElevatedButton("Save settings", icon=ft.Icons.SAVE, on_click=save_settings_click),
                ft.Text(f"Audio files: {OUTPUT_DIR}", size=11, color=ft.Colors.BLUE_GREY_500),
            ],
            spacing=12,
        ),
        padding=16,
    )

    tabs = ft.Tabs(
        selected_index=0,
        length=2,
        expand=True,
        content=ft.Column(
            expand=True,
            spacing=0,
            controls=[
                ft.TabBar(
                    tabs=[
                        ft.Tab(label="Discover", icon=ft.Icons.TRAVEL_EXPLORE),
                        ft.Tab(label="Settings", icon=ft.Icons.SETTINGS),
                    ]
                ),
                ft.TabBarView(
                    expand=True,
                    controls=[
                        ft.Row([search_panel, listen_panel], expand=True),
                        settings_panel,
                    ],
                ),
            ],
        ),
    )

    page.add(
        ft.Container(
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.HEADPHONES, color=ft.Colors.TEAL_700),
                                ft.Text("Research Audio Bot", size=20, weight=ft.FontWeight.BOLD),
                            ],
                            spacing=8,
                        ),
                        padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                        bgcolor=ft.Colors.WHITE,
                        border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.BLUE_GREY_100)),
                    ),
                    ft.Container(content=tabs, expand=True),
                    ft.Container(
                        content=ft.Column([progress, status], spacing=4),
                        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                        bgcolor=ft.Colors.GREY_100,
                    ),
                ],
                expand=True,
                spacing=0,
            ),
            expand=True,
        )
    )
    rebuild_results()
    _on_sort_change()
    page.update()


if __name__ == "__main__":
    main()
