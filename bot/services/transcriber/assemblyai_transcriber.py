import asyncio
import assemblyai as aai
from config import ASSEMBLYAI_API_KEY
from services.transcriber.base import TranscriberBase

# Strings literales — los enum aliases (aai.SpeechModel.xxx) no existen en el SDK
_SPEECH_MODELS = ["universal-3-pro", "universal-2"]


def _fmt_time(ms: int) -> str:
    total = ms // 1000
    h, r  = divmod(total, 3600)
    m, s  = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class AssemblyAITranscriber(TranscriberBase):

    def __init__(self) -> None:
        aai.settings.api_key = ASSEMBLYAI_API_KEY
        self._config = aai.TranscriptionConfig(
            speech_models=_SPEECH_MODELS,
            language_detection=True,
        )
        self._client = aai.Transcriber()

    # ── Diarización nativa ────────────────────────────────────────────────────

    def supports_diarization(self) -> bool:
        return True

    async def transcribe_with_diarization_long(self, file_path: str, num_speakers: int | None = None) -> str:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._diarize_sync, file_path, num_speakers)

    def _diarize_sync(self, file_path: str, num_speakers: int | None) -> str:
        config = aai.TranscriptionConfig(
            speech_models=_SPEECH_MODELS,
            language_detection=True,
            speaker_labels=True,
            speakers_expected=num_speakers,
        )
        transcript = self._client.transcribe(file_path, config)
        if transcript.status == aai.TranscriptStatus.error:
            raise RuntimeError(f"AssemblyAI error: {transcript.error}")

        if not transcript.utterances:
            return transcript.text or ""

        lines = []
        for utt in transcript.utterances:
            lines.append(f"`{_fmt_time(utt.start)}` *Hablante {utt.speaker}:* {utt.text}")
        return "\n\n".join(lines)

    # ── Transcripción sin diarización ─────────────────────────────────────────

    # AssemblyAI acepta archivos de cualquier tamaño — no necesita chunking
    async def transcribe_long(self, file_path: str) -> str:
        return await self.transcribe(file_path)

    async def transcribe_with_segments_long(self, file_path: str) -> list[dict]:
        return await self.transcribe_with_segments(file_path)

    async def transcribe(self, file_path: str) -> str:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._transcribe_sync, file_path)

    async def transcribe_with_segments(self, file_path: str) -> list[dict]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._segments_sync, file_path)

    def _transcribe_sync(self, file_path: str) -> str:
        transcript = self._client.transcribe(file_path, self._config)
        if transcript.status == aai.TranscriptStatus.error:
            raise RuntimeError(f"AssemblyAI error: {transcript.error}")
        return transcript.text or ""

    def _segments_sync(self, file_path: str) -> list[dict]:
        transcript = self._client.transcribe(file_path, self._config)
        if transcript.status == aai.TranscriptStatus.error:
            raise RuntimeError(f"AssemblyAI error: {transcript.error}")
        return [
            {"start": s.start / 1000, "end": s.end / 1000, "text": s.text}
            for s in (transcript.get_sentences() or [])
        ]
