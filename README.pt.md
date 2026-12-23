# Desveless — Bot de Telegram para transcrição e resumo de áudio

[Español](README.md) · [English](README.en.md) · **Português**

Bot de Telegram que recebe notas de voz, áudios, vídeos e links, transcreve o conteúdo, identifica os falantes e gera resumos com IA. Foi pensado para reuniões, notas de voz e conteúdo longo compartilhado pelo Telegram.

## Características

- **Áudio, voz, vídeo e URLs:** aceita notas de voz, arquivos de áudio/vídeo e links do Telegram.
- **Downloads além de 20 MB:** usa Pyrogram (MTProto) para baixar arquivos grandes que a Bot API não permite baixar.
- **Transcrição:** Groq Whisper (`whisper-large-v3-turbo` ou `whisper-large-v3`) ou AssemblyAI, configurável em tempo real.
- **Diarização de falantes:** agrupamento por características de voz (librosa + scikit-learn/KMeans) ou diarização nativa do AssemblyAI.
- **Resumos com IA:** Groq (`llama-3.3-70b-versatile`) com processamento em partes para transcrições longas.
- **Áudios longos:** divide o áudio em fragmentos e trata os tempos de espera entre partes.
- **Concorrência controlada:** limite configurável de transcrições simultâneas com fila de espera.
- **Controle de acesso:** administrador e usuários explicitamente autorizados, gerenciados com botões no Telegram.
- **Persistência:** MongoDB guarda usuários, transcrições e configurações.
- **Configuração ao vivo:** `/settings` permite mudar backend, modelo, diarização e concorrência sem reiniciar.

## Tecnologias

- Python 3.12
- `python-telegram-bot` e **Pyrogram** (MTProto)
- **Groq** e **AssemblyAI** para transcrição/resumo
- `librosa`, `scikit-learn`, `soundfile` para diarização e áudio
- **MongoDB 7**
- **Docker** + Docker Compose

## Estrutura do projeto

```
bot/
  main.py          Ponto de entrada e handlers do Telegram
  config.py        Variáveis de ambiente
  db/              MongoDB: usuários, transcrições e configurações
  handlers/        Comandos, administração, áudio, ajustes e resumos
  services/        Download MTProto, transcrição, chunking, diarização e resumo/concorrência
  handlers/summary_prompt.md
docker-compose.yml Stack com MongoDB + bot
start.sh / stop.sh / restart-bot.sh
```

## Início rápido

Requisitos: Docker + Docker Compose, token de bot do Telegram e credenciais dos provedores que você for usar.

```bash
cp .env.example .env
# Edite .env com seus tokens e chaves
./start.sh
```

Ou diretamente:

```bash
docker compose --env-file .env up --build -d
docker compose logs -f bot
```

Depois abra o bot no Telegram, envie `/start` e adicione seu ID do Telegram como `ADMIN_USER_ID`.

### Variáveis mínimas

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

`GROQ_API_KEY` é obrigatória para o backend Groq (padrão); `ASSEMBLYAI_API_KEY` é necessária para usar o AssemblyAI na transcrição ou na sua diarização nativa.

### Comandos

- `/start` — iniciar e registrar o usuário (o admin aprova ou autoriza)
- `/help` — ajuda
- `/my_transcriptions` — últimas transcrições do usuário
- `/settings` — (admin) backend de transcrição, modelo Whisper, diarização e transcrições simultâneas
- `/list_users`, `/add_user <id>`, `/remove_user <id>` — (admin) gestão de usuários

Envie uma nota de voz, áudio, vídeo ou link para iniciar uma transcrição. O bot pergunta quantos falantes existem se a diarização estiver ativada.

## Docker

Os contêineres são iniciados com:

```bash
docker compose --env-file .env up -d --build
```

O bot usa o MongoDB na rede interna do Compose; **não expõe portas do MongoDB para fora**. Os dados ficam no volume `mongo_data`. Os logs são salvos em `./logs`.

## Segurança

- Nunca envie `.env` nem `logs/` para o repositório.
- Use senhas fortes para o MongoDB e não publique a porta 27017.
- Mantenha `ADMIN_USER_ID` restrito: apenas o admin e usuários autorizados podem usar o bot.

## Licença

MIT — veja [LICENSE](LICENSE).
