# Research Audio Bot

Personal desktop app that finds popular research papers and turns AI summaries into audiobook-style narration.

## What it does

1. Search Semantic Scholar with keywords, year range, field, min citations, and open-access filter  
2. Generate a spoken-style summary (high-level / standard / deep dive) in your chosen language via Gemini free tier  
3. Narrate with Microsoft Edge neural voices (`edge-tts`), with adjustable reading speed  
4. Play in-app and keep MP3s under `~/.research-audio-bot/outputs/`

Designed for **about one audiobook per day** at **$0** using free API tiers.

## Requirements

- Windows / macOS / Linux  
- Python 3.11+ (3.12 recommended)  
- Free [Gemini API key](https://aistudio.google.com/apikey)  
- Optional free [Semantic Scholar API key](https://www.semanticscholar.org/product/api) (helps with rate limits)

## Setup

```powershell
cd "C:\Users\hukai\Projects\Research Audio bot"
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and set `GEMINI_API_KEY=...` (or paste the key in the app Settings tab).

## Run

```powershell
.\.venv\Scripts\Activate.ps1
python -m research_audio_bot
```

## Notes

- Paywalled papers: summary uses the **abstract** only (labeled in the UI). Prefer **Open access only** for deeper narrations.  
- Free Gemini quotas are plenty for one long summary/day.  
- `edge-tts` uses Microsoft’s public TTS endpoint (no key). If it ever breaks, local Piper can be added later.  
- Cached summaries and audio live in `~/.research-audio-bot/`.
