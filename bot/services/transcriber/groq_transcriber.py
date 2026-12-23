import asyncio
import os
from groq import AsyncGroq
from config import GROQ_API_KEY, WHISPER_MODEL
from services.transcriber.base import TranscriberBase


def _read_bytes(file_path: str) -> tuple[str, bytes]:
    with open(file_path, "rb") as f:
        return (os.path.basename(file_path), f.read())


class GroqTranscriber(TranscriberBase):

    def __init__(self) -> None:
        self._client = AsyncGroq(api_key=GROQ_API_KEY)

    async def _file_tuple(self, file_path: str) -> tuple[str, bytes]:
        """Lee el archivo en un thread para no bloquear el event loop."""
        return await asyncio.get_running_loop().run_in_executor(None, _read_bytes, file_path)

    async def transcribe(self, file_path: str) -> str:
        response = await self._client.audio.transcriptions.create(
            model=WHISPER_MODEL,
            file=await self._file_tuple(file_path),
            response_format="text",
        )
        return response.strip() if isinstance(response, str) else response.text.strip()

    async def transcribe_with_segments(self, file_path: str) -> list[dict]:
        response = await self._client.audio.transcriptions.create(
            model=WHISPER_MODEL,
            file=await self._file_tuple(file_path),
            response_format="verbose_json",
        )
        segments = response.segments or []
        return [
            {
                "start": seg["start"] if isinstance(seg, dict) else seg.start,
                "end":   seg["end"]   if isinstance(seg, dict) else seg.end,
                "text": (seg["text"] if isinstance(seg, dict) else seg.text).strip(),
            }
            for seg in segments
        ]
