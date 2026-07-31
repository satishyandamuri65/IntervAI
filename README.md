# 🎙️ IntervAI — Voice & Text AI Interview Coach

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge&logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/FastAPI-0.109-009688?style=for-the-badge&logo=fastapi&logoColor=white"/>
  <img src="https://img.shields.io/badge/Gemini_Live_API-AI-FF6F00?style=for-the-badge&logo=google&logoColor=white"/>
  <img src="https://img.shields.io/badge/WebSocket-Real--Time-blueviolet?style=for-the-badge"/>
  <img src="https://img.shields.io/badge/Netlify-Frontend-00C7B7?style=for-the-badge&logo=netlify&logoColor=white"/>
  <img src="https://img.shields.io/badge/Render-Backend-46E3B7?style=for-the-badge&logo=render&logoColor=white"/>
</p>

<p align="center">
  <b>A real-time AI-powered voice interview coach that conducts structured, adaptive mock interviews using Google Gemini Live API.</b>
</p>

---

## 🚀 Live Demo

| Service | URL |
|---|---|
| 🌐 **Frontend (Netlify)** | [sparkly-quokka-d03105.netlify.app](https://sparkly-quokka-d03105.netlify.app/?backend=intervai-qqsu.onrender.com) |
| ⚙️ **Backend (Render)** | [intervai-qqsu.onrender.com](https://intervai-qqsu.onrender.com) |

> ⚠️ Render free tier spins down after inactivity. First request may take ~50 seconds to wake up.

---

## ✨ Features

- 🎤 **Real-Time Voice Interview** — Bidirectional audio streaming via Google Gemini Live API
- 📈 **Structured Difficulty Levels** — Questions progress from Level 1 (Basic) to Level 5 (Expert)
- 🏢 **Job Track Selection** — Covers 18 roles across Product-Based and Service-Based companies
- 📄 **Resume Upload** — PDF/TXT resume ingestion to personalize interview questions
- 🧠 **Session Memory** — Stores session history and generates AI performance summaries
- 📊 **Post-Interview Report** — Tier rating, strengths, and improvement gaps
- 🔇 **Echo Cancellation** — Smart muting during model speech prevents audio feedback loops
- 🔒 **English-Only Mode** — Enforced English responses, no hallucinations or language drift
- 🗂️ **Session History** — Review and replay past interview transcripts
- 🌐 **Decoupled Deployment** — Static frontend on Netlify, WebSocket backend on Render

---

## 🏗️ Architecture

```
┌─────────────────────────────┐         ┌──────────────────────────────────┐
│     Netlify (Frontend)      │         │       Render (Backend)           │
│                             │         │                                  │
│  index.html                 │  HTTPS  │  FastAPI (main.py)               │
│  ├── Voice Recorder         │◄───────►│  ├── REST API Routes             │
│  ├── WebSocket Client       │   WSS   │  ├── WebSocket Proxy             │
│  ├── Audio Playback         │         │  ├── Session Manager             │
│  └── Interview UI           │         │  └── Summary Generator           │
└─────────────────────────────┘         │           │                      │
                                        │           ▼                      │
                                        │  SQLite (database.py)            │
                                        │           │                      │
                                        │           ▼                      │
                                        │  Google Gemini Live API          │
                                        └──────────────────────────────────┘
```

---

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3.12, FastAPI, Uvicorn |
| **AI Model** | Google Gemini 2.0 Flash Live API |
| **Real-Time Comms** | WebSockets (bidirectional audio proxy) |
| **Database** | SQLite via custom `database.py` module |
| **Frontend** | Vanilla HTML, CSS, JavaScript |
| **Frontend Host** | Netlify (static drag-and-drop deploy) |
| **Backend Host** | Render (Python web service) |

---

## 🛠️ Local Development Setup

### Prerequisites
- Python 3.12+
- A Google Gemini API Key ([Get one here](https://aistudio.google.com/app/apikey))

### 1. Clone the repository
```bash
git clone https://github.com/satishyandamuri65/IntervAI.git
cd IntervAI
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure environment variables
Create a `.env` file in the project root:
```env
GEMINI_API_KEY=your_gemini_api_key_here
```

### 4. Run the server
```bash
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 5. Open in browser
```
http://127.0.0.1:8000
```

---

## 🌍 Deployment Guide

### Backend → Render
1. Go to [dashboard.render.com](https://dashboard.render.com) → **New Web Service**
2. Connect your GitHub repo (`satishyandamuri65/IntervAI`)
3. Set the following:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python -m uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Add Environment Variable:
   - `GEMINI_API_KEY` = `your_api_key`
5. Deploy and copy your backend URL

### Frontend → Netlify
1. Go to [app.netlify.com/drop](https://app.netlify.com/drop)
2. Drag and drop `netlify_deploy.zip` onto the page
3. Open the deployed Netlify URL with your Render backend appended:
   ```
   https://your-netlify-site.netlify.app/?backend=your-render-app.onrender.com
   ```

---

## 📁 Project Structure

```
IntervAI/
├── main.py                  # FastAPI app — WebSocket proxy, REST API, session logic
├── database.py              # SQLite helper — session storage and retrieval
├── requirements.txt         # Python dependencies (pinned versions)
├── runtime.txt              # Python 3.12 runtime spec for Render
├── index.html               # Static frontend for Netlify deployment
├── templates/
│   └── index.html           # Full interview UI (served locally by FastAPI)
├── test_app.py              # REST API unit tests
├── .env                     # 🔒 Local secrets (never committed to Git)
└── .gitignore               # Excludes .env, *.db, __pycache__, etc.
```

---

## 🔒 Security

- `.env` file is **git-ignored** — API keys are never committed
- Backend API key is stored only in Render's **Environment Variables** dashboard
- CORS middleware is configured to allow cross-origin requests from the Netlify frontend

---

## 📝 License

This project is for educational and personal use. Built with ❤️ using Google Gemini Live API.
