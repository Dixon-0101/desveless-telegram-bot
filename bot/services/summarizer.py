import asyncio
import math
import logging
from pathlib import Path
from groq import AsyncGroq
from config import GROQ_API_KEY

logger = logging.getLogger(__name__)

_MODEL = "llama-3.3-70b-versatile"   # 12 000 TPM — más alto que el 8b (6 000)

_SINGLE_MAX_CHARS = 15_000   # llamada única → ≈7 000 tokens totales  (seguro)
_CHUNK_SIZE       = 28_000   # por chunk    → ≈9 500 tokens totales  (seguro)
_CHUNK_SLEEP      = 63       # segundos entre chunks (>60 para resetear ventana TPM)

_PROMPT_FILE = Path(__file__).parent.parent / "handlers" / "summary_prompt.md"

_SYSTEM = "Responde siempre en el mismo idioma de la transcripción."

_CHUNK_PROMPT = """\
Esta es la PARTE {part} de {total} de una transcripción larga.
Lista TODOS los puntos importantes, decisiones, acciones pendientes y datos clave.
Sé exhaustivo y conciso. Usa bullet points.

TRANSCRIPCIÓN:
{text}
"""

_FINAL_CHUNK_INTRO = """\
A continuación se presentan los puntos clave extraídos de cada parte de \
la transcripción completa de una reunión. Úsalos como base para tu análisis.

PUNTOS CLAVE POR PARTE:
{summaries}

---

"""


def _load_main_prompt() -> str:
    return _PROMPT_FILE.read_text(encoding="utf-8")


async def _call(client: AsyncGroq, user: str, max_tokens: int = 4096) -> str:
    resp = await client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user",   "content": user},
        ],
        temperature=0.2,
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content


def estimate_wait_minutes(text: str) -> int:
    if len(text) <= _SINGLE_MAX_CHARS:
        return 0
    n_chunks = math.ceil(len(text) / _CHUNK_SIZE)
    return math.ceil((n_chunks - 1) * _CHUNK_SLEEP / 60)


async def summarize(text: str) -> str:
    client      = AsyncGroq(api_key=GROQ_API_KEY)
    main_prompt = _load_main_prompt()

    if len(text) <= _SINGLE_MAX_CHARS:
        logger.info("Resumen directo (%d chars)", len(text))
        user_msg = f"{main_prompt}\n\nTRANSCRIPCIÓN:\n{text}"
        return await _call(client, user_msg)

    # Chunking jerárquico
    chunks = [text[i : i + _CHUNK_SIZE] for i in range(0, len(text), _CHUNK_SIZE)]
    logger.info("Resumen por chunks: %d chars → %d partes", len(text), len(chunks))

    chunk_summaries = []
    for i, chunk in enumerate(chunks, start=1):
        prompt  = _CHUNK_PROMPT.format(part=i, total=len(chunks), text=chunk)
        summary = await _call(client, prompt, max_tokens=512)
        chunk_summaries.append(f"### Parte {i}/{len(chunks)}\n{summary}")
        if i < len(chunks):
            logger.info("Esperando %ds (límite TPM Groq)...", _CHUNK_SLEEP)
            await asyncio.sleep(_CHUNK_SLEEP)

    combined = "\n\n".join(chunk_summaries)
    user_msg  = _FINAL_CHUNK_INTRO.format(summaries=combined) + main_prompt
    return await _call(client, user_msg)
