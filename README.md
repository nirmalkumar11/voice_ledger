# Awaaz Khata

Voice-first billing and credit (*udhaar*) ledger for kirana shops. Speak an order in Hindi, Hinglish, or English (Roman or Devanagari), verify the calculated preview read back aloud, and say **"haan"** to save or **"nahi"** to cancel/correct.

Works out of the box with **no `.env` file and no API keys** using the built-in rule parser.

---

## Quick Start (Docker)

From the project root (no `.env` file needed):

```bash
docker compose up --build
```

*(If your system uses the standalone Compose binary, run `docker-compose up --build`.)*

- Web app: **[http://localhost:3000](http://localhost:3000)**
- Backend health: **[http://localhost:3000/health](http://localhost:3000/health)** (proxied via nginx)
- Direct backend API docs: **[http://localhost:8000/docs](http://localhost:8000/docs)**

To verify the full stack end-to-end (uses Python stdlib only):

```bash
python3 scripts/smoke_test.py
```

To run the backend unit & API test suite inside Docker:

```bash
docker compose run --rm backend pytest -q
```

To reset all shop data back to the 20 seed items and 5 seed customers:

```bash
docker compose down -v
docker compose up
```

---

## Local Development (Without Docker)

**Terminal 1 — Backend (port 8000):**
```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**Terminal 2 — Frontend (port 5173, proxies `/api` and `/health` to `:8000`):**
```bash
cd frontend
npm install
npm run dev
```

Open **[http://localhost:5173](http://localhost:5173)**.

Run backend tests locally:
```bash
cd backend
pytest -q
```

Run smoke test against dev server:
```bash
python3 scripts/smoke_test.py --base http://localhost:5173
```

---

## Environment Variables

All environment variables are **optional**. Do not commit `.env` or real API keys.

| Variable | Where | Default | Meaning |
|---|---|---|---|
| `VITE_API_BASE` | frontend build | *(empty)* | Leave empty for same-origin `/api/...` requests (recommended). |
| `FRONTEND_PORT` | compose | `3000` | Host port for the nginx web app. |
| `BACKEND_PORT` | compose | `8000` | Host port for the FastAPI backend. |
| `ANTHROPIC_API_KEY` | compose, backend | *(empty)* | Optional Claude key. Empty or placeholder disables LLM and uses rule parser. |
| `GEMINI_API_KEY` | compose, backend | *(empty)* | Optional Google Gemini key (free tier via AI Studio). |
| `MODEL_NAME` | compose, backend | `claude-sonnet-5-5` | Model name used when an API key is active (`gemini-2.0-flash` for Gemini). |
| `CORS_ORIGINS` | compose, backend | `*` | Allowed CORS origins. |
| `DATABASE_URL` | backend | `sqlite:///./awaaz.db` | SQLite path (`sqlite:////data/awaaz.db` in Docker). |
| `LLM_TIMEOUT_SECONDS` | backend | `8` | LLM request timeout before falling back to rule parser. |
| `PENDING_TTL_MINUTES` | backend | `10` | Expiry window for unconfirmed pending actions. |
| `FUZZY_THRESHOLD` | backend | `80` | Minimum `rapidfuzz` score (0–100) for matches. |
| `SHOP_TIMEZONE` | backend | `Asia/Kolkata` | Timezone used for daily summary boundaries. |
| `SEED_ON_START` | backend | `true` | Seed 20 catalog items and 5 customers when tables are empty. |

---

## Browser & Voice Notes

- **Supported browsers:** Google Chrome or Microsoft Edge on desktop/Android provide `SpeechRecognition` (`webkitSpeechRecognition`) and `speechSynthesis`. Firefox/Safari have limited or no `SpeechRecognition` support — the app displays `"Voice: not supported, use typed input"` and remains fully usable via typed input and demo chips.
- **Secure context requirement:** Browsers allow microphone access only on `http://localhost` or `https://`. Opening via a LAN IP (such as `http://192.168.1.5:3000`) will block the microphone; typed input still works.
- **Internet dependency for Chrome speech-to-text:** Chrome's Web Speech API sends mic audio to Google's speech recognition service and requires internet access. If offline or blocked, use the typed input box (`Type instead (testing)`) or demo chips.
- **Voice quality:** Hindi/Hinglish text-to-speech voice quality varies by OS and browser. If a voice sounds unclear, open the gear **Settings** menu and switch **Reply language** to `English` or toggle **Voice replies** off.

---

## Troubleshooting

- **"Backend unreachable" in header:** Ensure the backend container or `uvicorn` is running and healthy (`curl http://localhost:3000/health`).
- **Mic permission denied:** Click the lock/tune icon in Chrome's address bar → allow **Microphone** → reload the page.
- **Port 3000 or 8000 already in use:** Run with custom ports:
  ```bash
  FRONTEND_PORT=3100 BACKEND_PORT=8100 docker compose up
  ```
- **Reset demo data before recording:** Run `docker compose down -v && docker compose up`.
- **Clean-machine start timing:** Pending verification on host with Docker Desktop running (`Starts in about N minutes on first run` — measure during clean-machine test from `spec.md` section 9).

---

## Architecture & Rules

- **No frontend math:** All prices, line totals, bill totals, and customer balances are computed in Python using integer paise and `Decimal` (`backend/app/services/billing.py` and `ledger.py`).
- **Confirm before save:** Nothing is written to SQLite until the user confirms via voice (`"haan"`) or the **Confirm** button.
- **No authentication:** Single-shop hackathon prototype.
