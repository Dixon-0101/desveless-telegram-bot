# Desveless — Bot de Telegram para transcripción y resumen de audio

**Español** · [English](README.en.md)

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-Bot-26A5E4?logo=telegram&logoColor=white)
![Pyrogram](https://img.shields.io/badge/Pyrogram-MTProto-2CA5E0)
![MongoDB 7](https://img.shields.io/badge/MongoDB-7-47A248?logo=mongodb&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License MIT](https://img.shields.io/badge/license-MIT-green)

Bot de Telegram que recibe notas de voz, audios, videos y enlaces (de Telegram, TikTok o YouTube), transcribe su contenido, identifica a los hablantes y genera resúmenes con IA. Está pensado para reuniones, apuntes de voz y contenido largo compartido por Telegram.

## Por qué importa

- En Telegram es normal compartir notas de voz y videos largos, pero un bot de la Bot API no puede descargar archivos de más de 20 MB.
- Desveless usa **Pyrogram (MTProto)** para bajar archivos grandes y enlaces de TikTok/YouTube, transcribe con **Groq Whisper** o **AssemblyAI**, separa hablantes y resume con IA; el resultado queda guardado en MongoDB.
- El acceso está restringido a un administrador y usuarios autorizados, y la configuración se cambia en caliente sin reiniciar el bot.

## Demo

![Demo de Desveless: transcripción de un video en Telegram](docs/assets/demo.gif)

Flujo real en Telegram: a partir de un video, el bot transcribe el audio, ofrece un resumen con los puntos más importantes y entrega la transcripción en Markdown.

## Flujo

```mermaid
flowchart LR
    U["Usuario autorizado<br/>Telegram"] --> B["Bot<br/>python-telegram-bot + Pyrogram"]
    B -->|nota de voz / audio / video| DL["Descarga MTProto<br/>sin límite de 20 MB"]
    B -->|enlace TikTok / YouTube| YT["yt-dlp + ffmpeg"]
    DL --> CH["Chunking de audio"]
    YT --> CH
    CH --> TR["Transcripción<br/>Groq Whisper o AssemblyAI"]
    TR --> DZ["Diarización<br/>librosa/KMeans o AssemblyAI"]
    DZ --> SM["Resumen con Groq"]
    SM --> B
    B --> DB[("MongoDB<br/>usuarios · transcripciones · ajustes")]
```

## Cómo se usa

1. Envía una nota de voz, un audio, un video o un enlace de TikTok, YouTube o una URL directa.
2. Si la diarización está activa, el bot pregunta: **«¿Cuántos hablantes hay en el audio?»** y ofrece botones con el número de hablantes.
3. El bot descarga el audio, lo parte si es largo, transcribe, separa hablantes y genera el resumen con las secciones definidas en `bot/handlers/summary_prompt.md`.
4. `/my_transcriptions` muestra las últimas transcripciones; `/settings` (admin) permite cambiar backend, modelo, diarización y concurrencia sin reiniciar.

## Características

- **Audio, voz, video, URLs, TikTok y YouTube:** acepta notas de voz, archivos de audio/video, enlaces de Telegram y enlaces de TikTok o YouTube (el audio se descarga con `yt-dlp`).
- **Descargas sin límite de 20 MB:** usa Pyrogram (MTProto) para descargar archivos grandes que la Bot API no permite bajar.
- **Transcripción:** Groq Whisper (`whisper-large-v3-turbo` o `whisper-large-v3`) o AssemblyAI, configurable en caliente.
- **Diarización de hablantes:** agrupación por características de voz (librosa + scikit-learn/KMeans) o diarización nativa de AssemblyAI.
- **Resúmenes con IA:** Groq (`llama-3.3-70b-versatile`) con procesamiento por fragmentos para transcripciones largas.
- **Audios largos:** divide el audio en fragmentos y maneja tiempos de espera entre partes.
- **Concurrencia controlada:** límite configurable de transcripciones simultáneas con cola de espera.
- **Control de acceso:** administrador y usuarios autorizados explícitamente, gestionados con botones en Telegram.
- **Persistencia:** MongoDB guarda usuarios, transcripciones y configuración.
- **Configuración en vivo:** `/settings` permite cambiar backend, modelo, diarización y concurrencia sin reiniciar.

## Tecnologías

- Python 3.12
- `python-telegram-bot` y **Pyrogram** (MTProto)
- **Groq** y **AssemblyAI** para transcripción/resumen
- `librosa`, `scikit-learn`, `soundfile` para diarización y audio
- `yt-dlp` (con runtime Deno) y `ffmpeg` para descargar videos de TikTok/YouTube y extraer su audio
- Cookies de YouTube opcionales (`./bot/cookies/youtube.txt` o `YTDLP_COOKIES_FILE`) si YouTube bloquea la IP del servidor
- **MongoDB 7**
- **Docker** + Docker Compose

## Estructura del proyecto

```
bot/
  main.py          Punto de entrada y handlers de Telegram
  config.py        Variables de entorno
  db/              MongoDB: usuarios, transcripciones y configuración
  handlers/        Comandos, administración, audio, ajustes y resúmenes
  services/        Descarga MTProto, TikTok/YouTube (yt-dlp), extracción de audio de video, transcripción, chunking, diarización y resumen/concurrencia
  handlers/summary_prompt.md
docker-compose.yml Stack con MongoDB + bot
start.sh / stop.sh / restart-bot.sh
```

## Inicio rápido

Requisitos: Docker + Docker Compose, token de bot de Telegram y credenciales de los proveedores que vayas a usar.

```bash
cp .env.example .env
# Edita .env con tus tokens y claves
./start.sh
```

O directamente:

```bash
docker compose --env-file .env up --build -d
docker compose logs -f bot
```

Luego abre el bot en Telegram, envía `/start` y agrega tu ID de Telegram como `ADMIN_USER_ID`.

### Variables mínimas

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

`GROQ_API_KEY` es necesaria para el backend Groq (por defecto); `ASSEMBLYAI_API_KEY` para usar AssemblyAI como transcripción o para su diarización nativa.

### Comandos

- `/start` — iniciar y registrar al usuario (el admin aprueba o autoriza)
- `/help` — ayuda
- `/my_transcriptions` — últimas transcripciones del usuario
- `/settings` — (admin) backend de transcripción, modelo Whisper, diarización y transcripciones simultáneas
- `/list_users`, `/add_user <id>`, `/remove_user <id>` — (admin) gestión de usuarios

Envía una nota de voz, un audio, un video, un enlace de TikTok, YouTube o una URL directa para iniciar una transcripción. El bot pregunta cuántos hablantes hay si la diarización está activada.

## Docker

Los contenedores se levantan con:

```bash
docker compose --env-file .env up -d --build
```

El bot usa MongoDB en la red interna de Compose; **no expone puertos de MongoDB al exterior**. Los datos quedan en el volumen `mongo_data`. Los logs se guardan en `./logs`.

## Seguridad

- Nunca subas `.env` ni `logs/` al repositorio.
- Usa contraseñas robustas para MongoDB y no publiques el puerto 27017.
- Mantén `ADMIN_USER_ID` restringido: solo el admin y los usuarios autorizados pueden usar el bot.

## Licencia

MIT — ver [LICENSE](LICENSE).
