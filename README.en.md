# Desveless — Telegram bot for audio transcription and summaries

[Español](README.md) · **English**

A Telegram bot that receives voice notes, audio, video and links (from Telegram, TikTok or YouTube), transcribes their content, identifies speakers and generates AI summaries. It is meant for meetings, voice notes and long content shared over Telegram.

## Features

- **Audio, voice, video, URLs, TikTok and YouTube:** accepts voice notes, audio/video files, Telegram links and TikTok or YouTube links (audio is downloaded with `yt-dlp`).
- **Downloads beyond 20 MB:** uses Pyrogram (MTProto) to download large files that the Bot API cannot fetch.
- **Transcription:** Groq Whisper (`whisper-large-v3-turbo` or `whisper-large-v3`) or AssemblyAI, switchable at runtime.
- **Speaker diarization:** voice-feature clustering (librosa + scikit-learn/KMeans) or AssemblyAI native diarization.
- **AI summaries:** Groq (`llama-3.3-70b-versatile`) with chunked processing for long transcripts.
- **Long audio:** splits audio into chunks and handles waits between parts.
- **Controlled concurrency:** configurable limit of simultaneous transcriptions with a waiting queue.
- **Access control:** administrator and explicitly authorized users managed with Telegram buttons.
- **Persistence:** MongoDB stores users, transcriptions and settings.
- **Live settings:** `/settings` changes backend, model, diarization and concurrency without restarting.

## Tech stack

- Python 3.12
- `python-telegram-bot` and **Pyrogram** (MTProto)
- **Groq** and **AssemblyAI** for transcription/summaries
- `librosa`, `scikit-learn`, `soundfile` for diarization and audio
- `yt-dlp` (with a Deno runtime) and `ffmpeg` to download TikTok/YouTube audio and extract it from video
- Optional YouTube cookies (`./bot/cookies/youtube.txt` or `YTDLP_COOKIES_FILE`) if YouTube blocks the server IP
- **MongoDB 7**
- **Docker** + Docker Compose

## Project structure

```
bot/
  main.py          Entry point and Telegram handlers
  config.py        Environment variables
  db/              MongoDB: users, transcriptions and settings
  handlers/        Commands, administration, audio, settings and summaries
  services/        MTProto download, TikTok/YouTube (yt-dlp), video audio extraction, transcription, chunking, diarization and summarization/concurrency
  handlers/summary_prompt.md
docker-compose.yml MongoDB + bot stack
start.sh / stop.sh / restart-bot.sh
```

## Quick start

Requirements: Docker + Docker Compose, a Telegram bot token and credentials for the providers you plan to use.

```bash
cp .env.example .env
# Edit .env with your tokens and keys
./start.sh
```

Or directly:

```bash
docker compose --env-file .env up --build -d
docker compose logs -f bot
```

Then open the bot in Telegram, send `/start` and add your Telegram ID as `ADMIN_USER_ID`.

### Minimum variables

```env
TELEGRAM_TOKEN=...
TELEGRAM_API_ID=...
TELEGRAM_API_HASH=...
GROQ_API_KEY=...
ASSEMBLYAI_API_KEY=...
MONGO_ROOT_USER=admin
MONGO_ROOT_PASSWORD=...
MONGO_URI=mongodb://admin:...@mongo:27017/?authSource=admin
ADMIN_USER_ID=123456789
```

`GROQ_API_KEY` is required for the default Groq backend; `ASSEMBLYAI_API_KEY` is required to use AssemblyAI for transcription or its native diarization.

### Commands

- `/start` — start and register the user (the admin approves or authorizes)
- `/help` — help
- `/my_transcriptions` — user's latest transcriptions
- `/settings` — (admin) transcription backend, Whisper model, diarization and simultaneous transcriptions
- `/list_users`, `/add_user <id>`, `/remove_user <id>` — (admin) user management

Send a voice note, audio, video, TikTok or YouTube link, or a direct URL to start a transcription. The bot asks how many speakers there are when diarization is enabled.

## Docker

Containers are started with:

```bash
docker compose --env-file .env up -d --build
```

The bot uses MongoDB on the internal Compose network; **MongoDB ports are not exposed outside**. Data stays in the `mongo_data` volume. Logs are stored in `./logs`.

## Security

- Never commit `.env` or `logs/` to the repository.
- Use strong MongoDB passwords and do not publish port 27017.
- Keep `ADMIN_USER_ID` restricted: only the admin and authorized users can use the bot.

## License

MIT — see [LICENSE](LICENSE).
