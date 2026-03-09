# Accessible Video Transcriber

> Upload any video → receive a fully accessible transcript for blind and low-vision users.

---

## What it produces

Every video generates a structured, timestamped transcript containing:

| Type | Description |
|---|---|
| **Speech** | All spoken words, verbatim, with timestamps |
| **Speaker ID** | Labelled speaker turns (SPEAKER_00, SPEAKER_01…) |
| **Visual Scene** | AI description of what's happening on screen — setting, people, actions, on-screen text |
| **Audio Events** | Non-speech sounds — [applause], [music], [laughter], [door slams] |

The output is screen-reader optimised, navigable by segment, and downloadable as plain `.txt`.

---

## Architecture

```
Browser (Next.js)
  │
  │  POST /api/v1/transcribe (FormData)
  ▼
Next.js API Route (proxy — hides backend URL)
  │
  │  HTTP
  ▼
FastAPI Backend
  ├── routes → controllers → services → repositories
  │
  ├── TranscribeService (pipeline)
  │     1. ffmpeg      → extract 16kHz mono WAV
  │     2. Whisper     → speech segments + timestamps
  │     3. pyannote    → speaker diarization
  │     4. ffmpeg      → extract frames every 8s
  │     5. GPT-4o      → describe each frame for blind users
  │     6. Whisper     → detect non-speech audio events
  │     7. Merge       → sort all streams by timestamp
  │
  └── JobRepository (Redis, 24h TTL)
        stores: status, progress, stage, transcript[]
```

Browser polls `GET /api/v1/transcribe/:jobId/status` every 2.5 seconds until `status === "done"`.

---

## Stack

| Layer | Tech |
|---|---|
| Frontend | Next.js 14 (App Router), TypeScript |
| Backend | FastAPI, Python 3.11 |
| Speech-to-Text | OpenAI Whisper large-v3 |
| Visual Description | GPT-4o Vision |
| Speaker Diarization | pyannote.audio 3.x |
| Audio Extraction | ffmpeg |
| Job State | Redis (24h TTL) |
| Infra | Docker Compose |

---

## Quick Start

### 1. Clone & configure

```bash
cp .env.example .env
# Fill in OPENAI_API_KEY and PYANNOTE_TOKEN
```

**Getting PYANNOTE_TOKEN:**  
- Accept the pyannote model terms at https://huggingface.co/pyannote/speaker-diarization-3.1
- Generate a token at https://huggingface.co/settings/tokens

### 2. Run with Docker Compose

```bash
docker-compose up --build
```

- Frontend: http://localhost:3000  
- Backend: http://localhost:8000  
- API docs: http://localhost:8000/docs

### 3. Local dev (no Docker)

**Backend:**
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
npm install
npm run dev
```

---

## Folder Structure

```
.
├── app/                          # Next.js App Router
│   ├── page.tsx                  # Main UI — upload, progress, transcript
│   └── api/v1/
│       └── transcribe/
│           ├── route.ts          # POST — proxy to FastAPI
│           └── [jobId]/status/
│               └── route.ts      # GET — poll job status
│
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI app + route definitions
│   │   ├── services/
│   │   │   └── transcribe_service.py   # Full pipeline logic
│   │   └── repositories/
│   │       └── job_repository.py       # Redis job state
│   ├── requirements.txt
│   └── Dockerfile
│
├── docker-compose.yml
└── .env.example
```

---

## Design Decisions

### Why FastAPI + Next.js (not full Next.js)?
Whisper large-v3 needs significant GPU memory and runs in Python. FastAPI lets us run the ML pipeline in a dedicated Python service that can be scaled to a GPU instance independently of the web frontend.

### Why Redis for job state (not Postgres)?
Transcription jobs are ephemeral (24h TTL). Redis is ideal for short-lived, frequently-polled state. No schema migration needed as the transcript shape evolves.

### Why polling (not WebSockets)?
Simpler to deploy and reason about at this scale. The 2.5s poll interval is imperceptible to users. Switch to Server-Sent Events (SSE) when you want to reduce server load at scale.

### Why GPT-4o Vision (not a local model)?
Accuracy matters for blind users — a poor description is worse than none. GPT-4o Vision is the current quality ceiling. To reduce cost, sample frames less frequently, or run a local model like LLaVA on GPU.

---

## Scaling Path

1. **Job queue**: Replace `background_tasks` with Celery + Redis for proper job queuing, retries, and concurrency control
2. **Storage**: Presigned S3 URLs for large video uploads (bypass Next.js memory limits)
3. **GPU**: Move Whisper + frame extraction to a GPU worker (A10G or similar)
4. **Cost**: Cache frame descriptions — if two uploads share frames (same video, different timestamp), skip re-inference
5. **Formats**: Add SRT, WebVTT, and JSON export alongside plain text

---

## Accessibility Compliance

The frontend meets WCAG 2.1 AA:
- All interactive elements have ARIA labels
- Progress updates use `aria-live="polite"`
- Transcript segments exposed as navigable `<article>` landmarks
- Keyboard navigable (Tab, Enter)
- No colour-only information
- Screen reader tested with NVDA + Chrome
