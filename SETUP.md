# Set up Fluentify on your computer

This guide takes you from a fresh clone to your first conversation.

**Contents:** [Before you start](#before-you-start) ·
[1. Get the code](#1-get-the-code) · [2. Database](#2-database) ·
[3. Backend](#3-backend) · [4. Frontend](#4-frontend) ·
[5. Speech](#5-choose-how-speech-works) · [6. Start](#6-start-the-app) ·
[7. Set up AI](#7-set-up-ai) · [Updating](#updating) ·
[Troubleshooting](#troubleshooting)

## Before you start

| You need | Version | Why |
| --- | --- | --- |
| [Python](https://www.python.org/downloads/) | 3.12 | Backend |
| [Node.js](https://nodejs.org/) | 22.22 or newer | Frontend (includes `npm`) |
| [PostgreSQL](https://www.postgresql.org/download/) with [pgvector](https://github.com/pgvector/pgvector) | tested with 16 | Your practice data and search by meaning |
| Git | any recent | Getting the code |
| An API key from [OpenRouter](https://openrouter.ai/keys), [OpenAI](https://platform.openai.com/api-keys) or [Anthropic](https://platform.claude.com/settings/keys) | | The AI tutor. The provider bills your account |
| [uv](https://docs.astral.sh/uv/) | any recent | Only for the local Kokoro voice |

**Which computer?** Fluentify is developed on a Mac with Apple Silicon, where
speech can run entirely on your computer. On Linux or an Intel Mac, local
transcription is not available, so choose cloud speech in step 5. Those systems
have not been tested. The launch scripts need Bash; on Windows, try
[WSL](https://learn.microsoft.com/windows/wsl/) (also untested).

## 1. Get the code

```bash
git clone https://github.com/Muhammad-Zain01/english-learning-app.git
```

```bash
cd english-learning-app
```

Run the commands below from this folder unless a step says otherwise.

## 2. Database

Fluentify needs a PostgreSQL database with the `pgvector` extension. Use one of
these options.

**Option A: PostgreSQL already on your computer.** Install `pgvector` for the
same PostgreSQL version your server runs (see the
[pgvector instructions](https://github.com/pgvector/pgvector#installation); with
Homebrew, `brew install pgvector` supports only some PostgreSQL versions). Then
create the database:

```bash
createdb english_learning_app
```

**Option B: Docker.** This starts PostgreSQL with `pgvector` included. Replace
`choose-a-password` with your own password.

```bash
docker run -d --name fluentify-db -e POSTGRES_PASSWORD=choose-a-password -e POSTGRES_DB=english_learning_app -p 127.0.0.1:5432:5432 -v fluentify-data:/var/lib/postgresql/data pgvector/pgvector:pg16
```

You don't need to create any tables. The migration in the next step does that.

## 3. Backend

Go to the backend folder:

```bash
cd backend
```

Create a virtual environment and install the packages:

```bash
python3.12 -m venv .venv
```

```bash
.venv/bin/python -m pip install -r requirements.txt
```

Create your settings file:

```bash
cp .env.example .env
```

Open `backend/.env` and set `DATABASE_URL`. This is the only value you must
fill in.

```env
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@127.0.0.1:5432/english_learning_app
```

- It must start with `postgresql+asyncpg://`.
- With the Docker option, `USER` is `postgres` and `PASSWORD` is the one you chose.
- A Homebrew PostgreSQL often uses your computer's user name with no password:
  `postgresql+asyncpg://yourname@127.0.0.1:5432/english_learning_app`.
- Write special characters in the password in
  [URL-encoded form](https://developer.mozilla.org/en-US/docs/Glossary/Percent-encoding)
  (`@` becomes `%40`).

**Don't put API keys in `.env`.** You add them in the app in step 7.

Create the tables:

```bash
.venv/bin/python -m alembic upgrade head
```

Add the starter vocabulary (712 words and phrases). This is optional but
recommended, and safe to run again.

```bash
.venv/bin/python scripts/seed.py vocabulary
```

If it says embeddings are unavailable, that is expected before you add a key.
The app creates them after you save an OpenAI or OpenRouter key. The lesson
library needs no import: the backend reads it when it starts.

## 4. Frontend

Go to the frontend folder:

```bash
cd ../frontend
```

```bash
npm ci
```

Then return to the project folder:

```bash
cd ..
```

## 5. Choose how speech works

Your tutor needs two things: **speech to text** (to understand you) and **text to
speech** (to talk back). Each can run on your computer or in the cloud, and you
can mix them.

| | On your computer | In the cloud |
| --- | --- | --- |
| Speech to text | Parakeet. Apple Silicon only | OpenAI or OpenRouter |
| Text to speech | Kokoro | OpenAI or OpenRouter |
| Cost | Free | Billed by the provider |
| Download | Yes, several GB | None |
| Privacy | Audio stays on your computer | Audio or reply text goes to the provider |

**Using cloud speech only?** Skip to [step 6](#6-start-the-app), then choose the
providers in step 7.

### Local speech to text: Parakeet

Apple Silicon Macs only. The download is about 2.5 GB and uses about 3 GB of
disk space. If it stops, run the command again to continue.

```bash
backend/.venv/bin/python backend/scripts/download_parakeet.py
```

### Local voice: Kokoro

This uses about 1.3 GB of disk space. It needs Git and `uv` (on a Mac:
`brew install uv`).

```bash
backend/.venv/bin/python backend/scripts/kokoro_service.py setup
```

It uses the Apple graphics chip on Apple Silicon and the processor elsewhere.
You can also run Kokoro with Docker; see the
[backend guide](backend/README.md#docker-alternative).

## 6. Start the app

From the project folder:

```bash
./start.sh
```

This starts the backend, the frontend and, if you installed it, the local Kokoro
voice. The first start takes longer while models load. Press **Ctrl+C** to stop
everything.

Open **<http://localhost:5173>**.

| Service | Address |
| --- | --- |
| App | <http://localhost:5173> |
| Backend | <http://localhost:8000> |
| Local Kokoro voice | <http://127.0.0.1:8880> |

## 7. Set up AI

Everything here happens in the app, and changes apply without a restart.

### Add an API key

Open **Settings → API keys**, paste a key and select **Save**.

![Settings page with fields for OpenRouter, OpenAI and Anthropic API keys](docs/images/settings-api-keys.jpg)

The app is set to use **OpenRouter** at first. If you add only an OpenAI or
Anthropic key, also change the provider under **AI model**.

| Provider | AI tutor | Speech to text | Text to speech | Word suggestions and memory recall |
| --- | :---: | :---: | :---: | :---: |
| OpenRouter | ✅ | ✅ | ✅ | ✅ |
| OpenAI | ✅ | ✅ | ✅ \* | ✅ |
| Anthropic | ✅ | — | — | — |

**The simplest choice is one OpenRouter key.** It covers every cloud feature.

With only an Anthropic key, use local speech or add a second provider for
speech. Word suggestions and memory recall also need an OpenAI or OpenRouter
key.

\* OpenAI has announced that its current text-to-speech models stop working on
**January 6, 2027**. For a cloud voice, choose OpenRouter.

**Where keys are kept:** in `backend/.secrets/provider-keys.json` on the
computer running the backend. Only your user account can read the file, and Git
ignores it. The browser only receives the last four characters of a saved key.

### Choose models

Under **Settings → AI model**, pick the provider and two models:

- **Tutor model:** replies to you, scores your English during sessions and
  writes personal lessons.
- **Background model:** writes progress reports, suggests words and checks lesson
  goals. A smaller model costs less.

Each provider starts with sensible defaults. You can choose another model from
the list or type its ID.

### Choose speech

Under **Settings → Voice & speech**, choose a provider for listening and for
speaking. **What each option needs** shows whether each one is ready and which
steps are missing. After installing something, select **Check again**.

![Voice and speech settings showing what each speech option needs](docs/images/settings-speech.jpg)

A cloud option becomes selectable after you save its key. For a cloud voice,
OpenRouter's `hexgrad/kokoro-82m` offers the same Kokoro voices as the local
setup.

### Have your first conversation

1. Select **New session**.
2. Press the microphone and allow microphone access.
3. Speak, then pause. Your message is sent after a short countdown.
4. Mira replies by voice. Wait for **Listening** before you speak again.

You can also type a message.

## Updating

```bash
git pull
```

```bash
backend/.venv/bin/python -m pip install -r backend/requirements.txt
```

```bash
cd backend && .venv/bin/python -m alembic upgrade head && cd ..
```

```bash
npm ci --prefix frontend
```

Your data and saved keys are kept.

The database migrations were combined into one file. If you set up this project
before that change and your database was not fully up to date, first run
`alembic upgrade head` with the older code.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| `Set a valid DATABASE_URL` or `must use the postgresql+asyncpg driver` | Check `DATABASE_URL` in `backend/.env` |
| `extension "vector" is not available` | Install `pgvector` for your PostgreSQL version, or use the Docker option |
| `AI settings could not load` or a missing table | Run `.venv/bin/python -m alembic upgrade head` in `backend/` |
| `Backend virtual environment not found` | Complete [step 3](#3-backend) |
| `Install frontend dependencies first` | Complete [step 4](#4-frontend) |
| A port is already in use | Stop the other program using port 5173, 8000 or 8880 |
| The tutor doesn't reply | Add a key for the provider chosen under **Settings → AI model**, and check your account has credit |
| A conversation won't start, or there is no voice | Check **Settings → Voice & speech**. Install and start Kokoro, or choose a cloud voice |
| Speech isn't turned into text | Install Parakeet on Apple Silicon, or choose a cloud provider |
| Word suggestions are off | Add an OpenAI or OpenRouter key |
| The microphone doesn't work | Open the app at `localhost` (or over HTTPS) and allow microphone access |
| The page says the backend can't be reached | Check the terminal for backend errors. If you changed ports, update `VITE_API_URL` in `frontend/.env.local` and `FRONTEND_ORIGIN` in `backend/.env` |

## Keep it private

Fluentify is built for **one learner on their own computer**. It has no sign-in.
Anyone who can reach the backend can read your practice data and use your API
keys, so don't expose it to a network or the internet.

## Next

- [Backend guide](backend/README.md): how speech, lessons, memory and reports work
- [Frontend guide](frontend/README.md): structure, voice behaviour and checks
