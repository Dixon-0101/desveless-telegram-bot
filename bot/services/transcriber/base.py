import asyncio
from abc import ABC, abstractmethod


class TranscriberBase(ABC):

    @abstractmethod
    async def transcribe(self, file_path: str) -> str:
        """Transcribe un fragmento de audio y devuelve el texto."""

    @abstractmethod
    async def transcribe_with_segments(self, file_path: str) -> list[dict]:
        """Transcribe y devuelve lista de {start, end, text}."""

    def supports_diarization(self) -> bool:
        """True si el backend implementa diarización nativa (evita el paso local)."""
        return False

    async def transcribe_with_diarization_long(self, file_path: str, num_speakers: int | None = None) -> str:
        """Transcripción + diarización integrada. Solo disponible si supports_diarization() es True."""
        raise NotImplementedError(f"{type(self).__name__} no soporta diarización nativa")

    async def transcribe_long(self, file_path: str) -> str:
        """Transcribe audio de cualquier duración dividiendo en fragmentos."""
        from services.chunker import split_audio, cleanup_chunks

        loop = asyncio.get_running_loop()
        chunks = await loop.run_in_executor(None, split_audio, file_path)
        try:
            texts = await asyncio.gather(*[self.transcribe(path) for path, _ in chunks])
            return " ".join(t for t in texts if t)
        finally:
            await asyncio.get_running_loop().run_in_executor(None, cleanup_chunks, chunks, file_path)

    async def transcribe_with_segments_long(self, file_path: str) -> list[dict]:
        """Transcribe con timestamps correctos para audio largo."""
        from services.chunker import split_audio, cleanup_chunks

        loop = asyncio.get_running_loop()
        chunks = await loop.run_in_executor(None, split_audio, file_path)
        try:
            all_segs = await asyncio.gather(
                *[self.transcribe_with_segments(path) for path, _ in chunks]
            )
            combined = []
            for (_, offset), segs in zip(chunks, all_segs):
                for seg in segs:
                    combined.append({
                        "start": seg["start"] + offset,
                        "end":   seg["end"]   + offset,
                        "text":  seg["text"],
                    })
            return combined
        finally:
            await asyncio.get_running_loop().run_in_executor(None, cleanup_chunks, chunks, file_path)
