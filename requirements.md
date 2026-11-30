# Awaaz Khata: Frontend, Docker and Test Requirements

> **For the coding assistant (Antigravity):** read this file first, then `spec.md`. Build everything described. Do not ask questions. Where something is unspecified, choose the simplest working option and note it in `README.md`.

## 1. Goal

The backend already exists (FastAPI on port 8000, built from the backend `spec.md`). Today you build four things on top of it:

1. **Frontend**: a mobile-first React single page app.
2. **Voice flow**: speak, get a read-back, say "haan" or "nahi", all hands-free.
3. **Docker**: one `docker compose up` that starts backend and frontend together.
4. **Clean-machine test**: proof that a fresh clone starts and works with no `.env` and no API key.

**Do not change the backend API contract.** Only fix backend bugs if a test proves one.

**Deadline is tonight (30 Nov, 11:59 pm).** Submit is final. Build in priority order (section 9) and cut anything marked P2 if time runs short.

## 2. Tech stack

| Layer | Choice |
|---|---|
| Language | JavaScript (plain JSX, no TypeScript) |
| Framework | React 18.3.1 |
| Build tool | Vite 5.4.8 |
| Styling | Tailwind CSS 3.4.13 |
| HTTP | axios 1.7.7 |
| Voice input | Browser Web Speech API (`SpeechRecognition`) |
| Voice output | Browser Speech Synthesis API (`speechSynthesis`) |
| Serving in Docker | nginx 1.27 (alpine), which also proxies `/api` to the backend |
| Node (build) | Node 20 |

No UI component library and no icon library. Use inline SVG or emoji.

## 3. Packages

`frontend/package.json` must contain:

```json
{
  "name": "awaaz-khata-frontend",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "axios": "1.7.7",
    "react": "18.3.1",
    "react-dom": "18.3.1"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "4.3.2",
    "autoprefixer": "10.4.20",
    "postcss": "8.4.47",
    "tailwindcss": "3.4.13",
    "vite": "5.4.8"
  }
}
```

Run `npm install` once and **commit `package-lock.json`**. The Docker build uses `npm ci`. If a version is unavailable, use the nearest stable one and note it in `README.md`.

## 4. Folder structure

```
awaaz-khata/
├── AGENTS.md
├── docker-compose.yml          # backend + frontend (replace the old file)
├── .env.example
├── .gitignore
├── README.md
├── scripts/
│   └── smoke_test.py           # stdlib-only end-to-end check
├── backend/                    # already built, plus a new .dockerignore
│   └── .dockerignore
└── frontend/
    ├── Dockerfile
    ├── .dockerignore
    ├── nginx.conf
    ├── package.json
    ├── package-lock.json
    ├── vite.config.js
    ├── postcss.config.js
    ├── tailwind.config.js
    ├── index.html
    └── src/
        ├── main.jsx
        ├── index.css                  # Tailwind directives
        ├── App.jsx                    # layout, tabs, wires everything
        ├── api.js                     # axios instance and API calls
        ├── state.js                   # reducer, initial state, action types
        ├── hooks/
        │   ├── useSpeechRecognition.js
        │   ├── useSpeechSynthesis.js
        │   └── useVoiceFlow.js        # the voice state machine
        ├── components/
        │   ├── Header.jsx
        │   ├── MicButton.jsx
        │   ├── TranscriptBox.jsx
        │   ├── TypedInput.jsx
        │   ├── DemoChips.jsx
        │   ├── PreviewCard.jsx
        │   ├── ClarificationCard.jsx
        │   ├── AnswerCard.jsx
        │   ├── MessageBanner.jsx
        │   ├── SettingsPanel.jsx
        │   ├── LedgerTab.jsx
        │   └── SummaryTab.jsx
        └── utils/
            └── format.js              # rupees, quantities, dates
```

## 5. Environment variables

All optional. The app must work with none set.

| Variable | Where | Default | Meaning |
|---|---|---|---|
| `VITE_API_BASE` | frontend build | empty (same origin) | Base URL of the API. Empty means requests go to `/api/...` on the same origin, which nginx (Docker) or the Vite proxy (dev) forwards to the backend |
| `FRONTEND_PORT` | compose | `3000` | Host port for the web app |
| `BACKEND_PORT` | compose | `8000` | Host port for the backend |
| `ANTHROPIC_API_KEY` | compose, backend | empty | Optional. Enables the LLM parser |
| `MODEL_NAME` | compose, backend | `claude-sonnet-5-5` | Model used when a key is set |
| `CORS_ORIGINS` | compose, backend | `*` | Allowed origins |

`.env.example` at the project root lists all of these with placeholder values (for example `ANTHROPIC_API_KEY=your-key-here`). Never commit a real key or a real `.env`.

## 6. Docker

### 6.1 `docker-compose.yml` (project root, replaces the backend-only file)

```yaml
services:
  backend:
    build: ./backend
    ports:
      - "${BACKEND_PORT:-8000}:8000"
    environment:
      ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}
      MODEL_NAME: ${MODEL_NAME:-claude-sonnet-5-5}
      DATABASE_URL: sqlite:////data/awaaz.db
      CORS_ORIGINS: ${CORS_ORIGINS:-*}
    volumes:
      - awaaz_data:/data
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 10s
      timeout: 5s
      retries: 5

  frontend:
    build: ./frontend
    ports:
      - "${FRONTEND_PORT:-3000}:80"
    depends_on:
      backend:
        condition: service_healthy

volumes:
  awaaz_data:
```

Do not use `env_file`. The stack must start when no `.env` exists.

### 6.2 `frontend/Dockerfile`

```dockerfile
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
```

### 6.3 `frontend/nginx.conf`

```nginx
server {
  listen 80;
  server_name _;
  root /usr/share/nginx/html;
  index index.html;

  location /api/ {
    proxy_pass http://backend:8000;
    proxy_set_header Host $host;
    proxy_read_timeout 30s;
  }

  location = /health {
    proxy_pass http://backend:8000/health;
  }

  location / {
    try_files $uri /index.html;
  }
}
```

### 6.4 `frontend/vite.config.js` (dev proxy)

```js
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/health": "http://localhost:8000",
    },
  },
});
```

### 6.5 Ignore files

`frontend/.dockerignore`:
```
node_modules
dist
.env
```

`backend/.dockerignore`:
```
.venv
__pycache__
*.pyc
*.db
.env
.pytest_cache
```

`.gitignore` (root):
```
.env
node_modules/
dist/
.venv/
__pycache__/
*.pyc
*.db
.pytest_cache/
```

## 7. Antigravity workflow

1. Put `spec.md` and `requirements.md` for this task in the project root (rename the old backend ones to `backend/spec.md` and `backend/requirements.md` first, so the agent finds both sets).
2. Create `AGENTS.md` at the project root (provided with these files). It tells the agent which files to read and which rules to follow.
3. In Agent Manager, give the first agent this task: *"Read AGENTS.md, requirements.md and spec.md. Build the frontend, voice flow and Docker setup in the order given in requirements.md section 9. Review your implementation plan against spec.md before coding."*
4. Review the implementation plan quickly (a few minutes), then approve it.
5. **Browser testing:** Antigravity's browser agent can open `http://localhost:5173`, click buttons and take screenshots. It cannot speak into a microphone, so ask it to test using the typed input and the demo chips. Test the real voice yourself in Chrome.
6. Once the frontend works, you may start a second agent for Docker, `smoke_test.py` and `README.md`, since those touch different files.

## 8. Functional requirements checklist

Details for every item are in `spec.md`.

- **FR-1** Mic button starts speech recognition; the final transcript is sent to `POST /api/parse`.
- **FR-2** Typed input and demo chips send the same text through the same path, for machines without a mic.
- **FR-3** Preview card shows customer, lines, total, payment type, warnings, with Confirm and Cancel buttons.
- **FR-4** The reply (`speak_text`) is read aloud, and also shown as text.
- **FR-5** After a preview or a clarification question, the app listens again automatically, so the user can say "haan", "nahi" or a correction without tapping.
- **FR-6** Clarification card shows the question and tappable options; voice answers also work.
- **FR-7** Answer card for balance queries; Summary tab for the daily summary.
- **FR-8** Ledger tab: customer list with balances, tap for ledger entries.
- **FR-9** Header badges: Online or Offline, and AI parser on or "key not set (rule mode)".
- **FR-10** Settings: mic language, reply language, voice replies on or off, auto-listen on or off (saved in `localStorage`).
- **FR-11** Unsupported browser or denied mic: clear message, typed input still works.
- **FR-12** Docker: `docker compose up --build` serves the app at `http://localhost:3000`, with `/api` proxied to the backend.
- **FR-13** `scripts/smoke_test.py` checks the whole stack and exits non-zero on failure.

## 9. Build order and priorities

Time-box each block. If a block overruns, cut P2 items, never P0.

| Block | Work | Priority |
|---|---|---|
| 1 | Vite + React + Tailwind skeleton, `api.js`, header, tabs, typed input, demo chips calling `/api/parse` | **P0** |
| 2 | Preview card, Confirm and Cancel buttons, clarification card, answer card | **P0** |
| 3 | `useSpeechRecognition`, `useSpeechSynthesis`, `useVoiceFlow`: mic, read-back, auto-listen, "haan" and "nahi" | **P0** |
| 4 | Dockerfile, `nginx.conf`, compose, `.env.example`, `.gitignore`, `.dockerignore` | **P0** |
| 5 | `scripts/smoke_test.py` and the clean-machine test (`spec.md` section 9) | **P0** |
| 6 | Ledger tab and Summary tab | **P1** |
| 7 | Settings panel, error mapping polish, `README.md` | **P1** |
| 8 | Offline badge and unsent-transcript retry list | **P2** |

**Cut line:** if the voice loop is not working at the end of block 3, ship tap-to-talk (one utterance per tap, no auto-listen) plus typed input and demo chips. Do not drop Docker or the clean-machine test.

## 10. Definition of done

All must pass:

- [ ] `docker compose up --build` starts both services from a fresh clone with no `.env`.
- [ ] `http://localhost:3000` shows the main screen with no API key, and the header shows "key not set (rule mode)".
- [ ] `python scripts/smoke_test.py` passes against `http://localhost:3000`.
- [ ] In Chrome, the full voice demo in `spec.md` section 10 works end to end.
- [ ] Every demo chip works without a microphone.
- [ ] The clean-machine test in `spec.md` section 9 passes and its timing is recorded in `README.md`.
- [ ] `README.md` has the quick start, environment table, browser notes, and a troubleshooting list.
- [ ] No secrets in the repo: `git grep -n "sk-ant"` returns nothing, and `.env` is not tracked.

## 11. Submission checklist (tonight)

These are outside the build but decide whether the submission counts:

- [ ] Public GitHub repo, opened in a private window to confirm it is visible without login.
- [ ] YouTube demo, public or unlisted, **3 minutes or less**. Vimeo and Google Drive are rejected.
- [ ] Pitch deck as a PDF, at most 30 pages and 10 MB, with real text (images are not read): problem and solution, addressable market, third-party dependencies with cost and availability risks, go-to-market.
- [ ] Optional live link (small bonus; skip it if time is short).
- [ ] Submit with at least 2 hours to spare. After Submit, links are checked within about a minute, and a failed check sends the entry back to draft with an email so you can fix it.
- [ ] Check the portal's time zone for the 11:59 pm deadline.

## 12. Coding rules

- Keep components small and readable. One responsibility per file.
- State lives in one reducer (`state.js`), and the voice flow is the only place that talks to the speech APIs.
- Business logic stays in the backend. The frontend never calculates totals, prices or balances; it only displays what the API returns.
- Never hard-code `localhost:8000`. Use relative `/api` URLs.
- Every `speechSynthesis` and `SpeechRecognition` call is wrapped in try/catch and feature-detected.
- Buttons are at least 48 px high. Colors have enough contrast to read in a shop with sunlight on the screen.
- No `console.log` noise in the final build.
