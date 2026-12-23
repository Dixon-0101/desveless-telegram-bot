import os

TELEGRAM_TOKEN    = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_API_ID   = int(os.environ["TELEGRAM_API_ID"])
TELEGRAM_API_HASH = os.environ["TELEGRAM_API_HASH"]
GROQ_API_KEY   = os.environ.get("GROQ_API_KEY", "")
ASSEMBLYAI_API_KEY = os.environ.get("ASSEMBLYAI_API_KEY", "")
WHISPER_MODEL  = os.environ.get("WHISPER_MODEL", "whisper-large-v3-turbo")

# MongoDB
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://mongo:27017")
MONGO_DB  = os.environ.get("MONGO_DB", "desveless_bot")
ADMIN_USER_ID = int(os.environ["ADMIN_USER_ID"])
