<p align="center">
  <img src="docs/images/banner.jpg" alt="Fluentify: practise speaking English with an AI tutor that corrects you and remembers what to practise next" width="100%">
</p>

<h3 align="center">A self-hosted AI tutor for practising spoken English</h3>

<p align="center">
  Talk out loud, get gentle corrections while you speak, and turn your own mistakes into lessons.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-0066ff"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-0066ff?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-backend-0066ff?logo=fastapi&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-0066ff?logo=react&logoColor=white">
  <img alt="PostgreSQL with pgvector" src="https://img.shields.io/badge/PostgreSQL-pgvector-0066ff?logo=postgresql&logoColor=white">
</p>

<p align="center">
  <a href="#-what-you-get">Features</a> ·
  <a href="#-a-look-inside">Screenshots</a> ·
  <a href="#-quick-start">Quick start</a> ·
  <a href="SETUP.md"><b>Setup guide</b></a> ·
  <a href="#-how-it-works">How it works</a>
</p>

---

## 👋 What is Fluentify?

Reading and grammar exercises don't teach you to **speak**. Fluentify gives you a
patient partner to speak with: **Mira**, an AI tutor who listens, answers by
voice and shows you how to say things better, without stopping the conversation.

It also remembers. The mistakes you repeat, the words you are learning and the
things you tell Mira shape what you practise next.

It runs on your own computer. Your practice history stays in your own database,
you bring your own AI key, and you can read and change every part of it.

## ✨ What you get

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🎙️ Hands-free conversation</h3>
      Just talk. The app notices when you stop speaking, sends your message and
      reads Mira's reply aloud. You can type too.
    </td>
    <td width="50%" valign="top">
      <h3>✏️ Corrections you can see</h3>
      Cards inside the chat compare what you said with a better version and
      explain grammar, vocabulary and more natural phrasing.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>📈 Live scores</h3>
      Grammar, vocabulary and fluency scores update during a conversation, next to
      your practice time and daily goal.
    </td>
    <td valign="top">
      <h3>🎯 480 guided lessons</h3>
      Fix a mistake, grow your range, try a conversation style or role-play a real
      situation. Plan 30 days, review on a schedule, or ask for a lesson written
      from your own mistakes.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>📚 Vocabulary that gets used</h3>
      Start with 712 words and phrases and add your own. Mira suggests ones that
      fit the topic and ticks them off when you use them.
    </td>
    <td valign="top">
      <h3>🧠 Memory and weekly reports</h3>
      See recurring mistakes and what Mira remembers about you. Weekly reports
      estimate your CEFR level (A1–C2) and suggest what to practise.
    </td>
  </tr>
</table>

> Fluentify works from a transcript of your speech. It does **not** score your
> pronunciation or accent. Its scores and CEFR levels are AI estimates for
> practice, not an official assessment.

## 👀 A look inside

<table>
  <tr>
    <td width="50%" align="center">
      <a href="docs/images/conversation.jpg"><img src="docs/images/conversation.jpg" alt="A conversation with correction and vocabulary cards, live scores and suggested words"></a>
      <br><sub><b>Conversation</b> with corrections and live scores</sub>
    </td>
    <td width="50%" align="center">
      <a href="docs/images/dashboard.jpg"><img src="docs/images/dashboard.jpg" alt="Dashboard with level, practice time, streak, today's lessons and skills"></a>
      <br><sub><b>Dashboard</b> with your streak and today's plan</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <a href="docs/images/lessons.jpg"><img src="docs/images/lessons.jpg" alt="Lessons page with a 30-day plan and a personal lesson generator"></a>
      <br><sub><b>Lessons</b> with a 30-day plan</sub>
    </td>
    <td align="center">
      <a href="docs/images/progress.jpg"><img src="docs/images/progress.jpg" alt="Weekly progress report with CEFR level, skill rings and a study plan"></a>
      <br><sub><b>Weekly report</b> with a study plan</sub>
    </td>
  </tr>
</table>

<sub>Screenshots show made-up sample data.</sub>

## 🔌 Choose your AI

Pick providers and models in the app under **Settings**. There are no keys to put
in configuration files.

| Job | On your computer | OpenRouter | OpenAI | Anthropic |
| --- | :---: | :---: | :---: | :---: |
| AI tutor | — | ✅ | ✅ | ✅ |
| Speech to text | ✅ Parakeet¹ | ✅ | ✅ | — |
| Text to speech | ✅ Kokoro | ✅ | ✅² | — |

<sub>
¹ Apple Silicon Macs only.
² OpenAI has announced that its current speech models stop working on January 6, 2027.
</sub>

**What leaves your computer?** The AI tutor is always a cloud model, so your
conversation text, and the learning context the tutor needs, go to the provider
you choose. With local speech, your audio stays on your computer. With cloud
speech, audio or reply text goes to that provider too. Providers bill your own
account.

## 🚀 Quick start

You need **Python 3.12**, **Node.js 22.22+**, **PostgreSQL with pgvector** and an
API key. The **[setup guide](SETUP.md)** explains each step, including the
database, local speech and fixes for common problems.

```bash
git clone https://github.com/Muhammad-Zain01/english-learning-app.git
```

After [setting up the database, backend and frontend](SETUP.md#2-database), run
this from the project folder:

```bash
./start.sh
```

Open **<http://localhost:5173>**, go to **Settings → API keys**, add your key and
start talking.

Fluentify is developed on macOS with Apple Silicon. Linux, Intel Macs and Windows
(through WSL) have not been tested; they need cloud speech to text.

> [!WARNING]
> Fluentify is made for one learner on their own computer and has **no sign-in**.
> Don't expose it to a network or the internet.

## 🧩 How it works

```mermaid
flowchart LR
    You([🧑 You]) -- speak --> Web["Web app<br/>React"]
    Web -- "audio over WebSocket" --> API["Backend<br/>FastAPI"]
    API --> STT["Speech to text<br/>Parakeet or cloud"]
    API --> LLM["AI tutor<br/>your chosen model"]
    API --> TTS["Text to speech<br/>Kokoro or cloud"]
    API <--> DB[("PostgreSQL<br/>+ pgvector")]
    API -- "reply, cards and voice" --> Web
```

1. The browser detects when you start and stop speaking.
2. The backend turns your recording into text.
3. The tutor model replies, using your level, recent messages, vocabulary and
   what it remembers.
4. The reply is spoken while it is still being written, with any correction
   cards shown in the chat.
5. Background checks update your scores, memory and word suggestions.

## 🛠️ Built with

| Part | Technology |
| --- | --- |
| Frontend | React 19, Vite, Ant Design, React Router, Recharts |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Data | PostgreSQL with pgvector |
| Voice | [Silero VAD](https://github.com/snakers4/silero-vad) in the browser, [Parakeet](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) with MLX, [Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI) |

```text
backend/     API, voice pipeline, lessons, prompts, seed data and tests
frontend/    Web app and tests
brand/       Logo files
docs/        Images used in the documentation
start.sh     Starts the whole app
LICENSE      MIT license
```

## 🤝 Contributing

Ideas, bug reports and pull requests are welcome. Before changing code, read the
[interface rules](AGENTS.md), the [backend rules](backend/AGENTS.md) and the
[architecture](backend/ARCHITECTURE.md).

Run the checks before opening a pull request:

```bash
cd backend && .venv/bin/python -m pip install -r requirements-dev.txt && .venv/bin/python -m ruff check . && .venv/bin/python -m ruff format --check . && .venv/bin/python -m pytest
```

```bash
cd frontend && npm run lint && npm test && npm run build
```

More detail: **[Setup](SETUP.md)** · **[Backend](backend/README.md)** ·
**[Frontend](frontend/README.md)** · **[Design system](frontend/DESIGN_SYSTEM.md)**

## 📄 License

Fluentify is open source under the [MIT License](LICENSE). You can use, change
and share it, including commercially, as long as you keep the copyright and
license notice. It comes without any warranty.

The speech models, libraries and fonts it uses are not covered by this license;
each has its own terms.

---

<p align="center">
  <img src="brand/fluentify-icon.svg" alt="" width="56"><br>
  <sub>Speak a little every day.</sub>
</p>
