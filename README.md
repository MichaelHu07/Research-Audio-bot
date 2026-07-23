# Research Audio Bot

Personal desktop app that finds popular research papers and turns AI summaries into audiobook-style narration.

## What it does

1. Search OpenAlex (default) or Semantic Scholar with keywords, year range, field, min citations, and open-access filter  
2. Generate a spoken-style summary (high-level / standard / deep dive) in your chosen language via Gemini free tier  
3. Narrate with Microsoft Edge neural voices (`edge-tts`), with adjustable reading speed  
4. Play in-app and keep MP3s under `~/.research-audio-bot/outputs/`

Designed for **about one audiobook per day** at **$0** using free API tiers.

## Requirements

- Windows / macOS / Linux  
- Python 3.11+ (3.12 recommended)  
- Free [Gemini API key](https://aistudio.google.com/apikey)  
- Free [OpenAlex API key](https://openalex.org/settings/api) (recommended; ~30 seconds to create)  
- Optional [Semantic Scholar API key](https://www.semanticscholar.org/product/api) (fallback only)

## Setup

```powershell
cd "C:\Users\hukai\Projects\Research Audio bot"
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env`:

```
GEMINI_API_KEY=your_gemini_key
OPENALEX_API_KEY=your_openalex_key
```

## Run

```powershell
.\.venv\Scripts\Activate.ps1
python -m research_audio_bot
```

## Notes

- **Gemini** free tier covers Flash models (default `gemini-3.6-flash`). One long summary/day is well within free quotas. Free-tier prompts may be used to improve Google’s products.  
- **OpenAlex** is the default search source: free key → about **1,000 searches/day**. Semantic Scholar’s anonymous limit is shared/global and often 429s quickly — use it only with a key, or stick to OpenAlex.  
- Paywalled papers: summary uses the **abstract** only (labeled in the UI). Prefer **Open access only** for deeper narrations.  
- `edge-tts` uses Microsoft’s public TTS endpoint (no key).  
- Cached summaries and audio live in `~/.research-audio-bot/`.
