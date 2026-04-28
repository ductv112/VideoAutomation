# ToolViewYoutube

AI Sci-Fi Video Producer (CLI). One-line:
`python -m src create --quick "abandoned mining station on Europa"`

See `.planning/PROJECT.md` for vision; `.planning/phases/01-foundation-smoke-test/` for current work.

## Setup
1. Install Python 3.12 and FFmpeg 7.1+ (release-full).
2. `py -3.12 -m venv .venv && .venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (POSIX).
3. `pip install -e .[dev]`
4. `cp .env.example .env` and fill in API keys (only required for non-dry-run).

## Bundled Assets
- `assets/placeholder.png` — 1920x1080 PNG starfield used by the Phase 1 minimal render
  (see `.planning/phases/01-foundation-smoke-test/01-01-SUMMARY.md` for source).
- `assets/fonts/Montserrat-SemiBold.ttf` — subtitle burn-in font, SIL Open Font License
  (Google Fonts / Julieta Ulanovsky).
