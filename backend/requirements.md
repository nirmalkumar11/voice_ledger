# Awaaz Khata: Backend Requirements

> **For the coding assistant:** read this file first, then `spec.md`. Build the complete backend exactly as described. Do not ask questions. Where something is unspecified, choose the simplest working option and note it in `README.md`.

## 1. Goal

Build the **backend only** of Awaaz Khata, a voice-first billing and credit (udhaar) ledger for kirana shops. The frontend is built later and talks to this backend over HTTP.

The backend must:

- accept a **text transcript** of what the shopkeeper said (Hindi, Hinglish or English, in Roman or Devanagari script),
- understand it, match it against the shop's catalog and customers, and calculate the bill,
- ask for confirmation, then save it,
- answer balance and daily-summary questions.

**Hard requirement:** `docker compose up` must start the backend and work with **no `.env` file and no API keys**. An LLM is optional. A rule-based parser must handle everything without it.

## 2. Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.11 |
| Web framework | FastAPI 0.115.0 with Uvicorn 0.30.6 |
| Validation | Pydantic 2.9.2 |
| Database | SQLite through SQLAlchemy 2.0.35 |
| Fuzzy matching | rapidfuzz 3.10.0 |
| Optional LLM | Anthropic API through the `anthropic` package (default model `claude-sonnet-5-5`) |
| Tests | pytest 8.3.3 |
| Packaging | Docker and Docker Compose |

Voice capture (speech to text and text to speech) happens in the browser, so the backend never receives audio.

## 3. Packages

Create `backend/requirements.txt` with exactly:

```
fastapi==0.115.0
uvicorn==0.30.6
pydantic==2.9.2
SQLAlchemy==2.0.35
anthropic==0.34.2
rapidfuzz==3.10.0
python-dotenv==1.0.1
tzdata==2024.2
pytest==8.3.3
httpx==0.27.2
```

- `tzdata` is needed because the slim Docker image has no timezone database.
- `httpx` is needed by FastAPI's `TestClient`.
- If a version conflicts or is unavailable, use the nearest compatible stable version and mention it in `README.md`.

## 4. Folder structure

```
awaaz-khata/
├── docker-compose.yml
├── .env.example
├── README.md
└── backend/
    ├── Dockerfile
    ├── requirements.txt
    ├── app/
    │   ├── __init__.py
    │   ├── main.py            # app creation, CORS, router registration, startup (create tables + seed)
    │   ├── config.py          # reads environment variables, with defaults
    │   ├── db.py              # engine, SessionLocal, Base, get_db dependency
    │   ├── models.py          # SQLAlchemy tables
    │   ├── schemas.py         # Pydantic request/response models and ParsedIntent
    │   ├── seed.py            # seed catalog and customers on first start
    │   ├── routers/
    │   │   ├── __init__.py
    │   │   ├── parse.py       # POST /api/parse, /api/confirm, /api/cancel
    │   │   ├── catalog.py     # GET/POST /api/catalog
    │   │   ├── customers.py   # GET/POST /api/customers, GET /api/ledger/{id}
    │   │   └── summary.py     # GET /api/summary/today, GET /api/transactions
    │   └── services/
    │       ├── __init__.py
    │       ├── flow.py            # dialogue manager: pending states, confirm/cancel/correct/clarify
    │       ├── parser_service.py  # LLM first (if key set), rule parser as fallback
    │       ├── llm_parser.py      # Anthropic call, JSON validation
    │       ├── rule_parser.py     # keyword and pattern parser (no network)
    │       ├── numbers.py         # number words and digits (Roman + Devanagari)
    │       ├── units.py           # unit aliases and conversion
    │       ├── matcher.py         # fuzzy match customers and items
    │       ├── billing.py         # money maths in Decimal/paise
    │       ├── ledger.py          # balances, ledger entries, daily summary
    │       └── speak.py           # speak_text templates (Hinglish and English)
    └── tests/
        ├── test_numbers.py
        ├── test_units.py
        ├── test_matcher.py
        ├── test_billing.py
        ├── test_rule_parser.py
        └── test_flow_api.py
```

## 5. Environment variables

All are **optional**. The app must start with none set.

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | empty | If empty or a placeholder (`your-key-here`), the LLM is disabled and only the rule parser is used. |
| `MODEL_NAME` | `claude-sonnet-5-5` | Model used when the key is set. |
| `DATABASE_URL` | `sqlite:///./awaaz.db` | SQLite file path. Docker sets `sqlite:////data/awaaz.db`. |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins. |
| `LLM_TIMEOUT_SECONDS` | `8` | LLM call timeout. |
| `PENDING_TTL_MINUTES` | `10` | How long an unconfirmed entry stays valid. |
| `FUZZY_THRESHOLD` | `80` | Minimum rapidfuzz score (0-100) to accept a match. |
| `SHOP_TIMEZONE` | `Asia/Kolkata` | Used to decide what "today" means. |
| `SEED_ON_START` | `true` | Seed catalog and customers when the tables are empty. |

Create `.env.example` at the project root listing every variable above with placeholder values (for example `ANTHROPIC_API_KEY=your-key-here`). Never commit real keys.

## 6. Docker

**`backend/Dockerfile`**

```dockerfile
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**`docker-compose.yml`** (project root; a frontend service is added later):

```yaml
services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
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

volumes:
  awaaz_data:
```

Do not use `env_file`, so the stack starts even when no `.env` exists.

## 7. Functional requirements checklist

Details for each item are in `spec.md`.

- **FR-1** `POST /api/parse` takes a transcript and returns a preview and a `speak_text` for a write command, or an immediate answer for a read command.
- **FR-2** Supported intents: `create_bill`, `add_credit`, `record_payment`, `query_balance`, `correct_last`, `daily_summary`, plus `confirm` and `cancel` while an entry is pending.
- **FR-3** Understand Hindi, Hinglish and English, in Roman and Devanagari script, including Indian number words (dedh, dhai, sava, paune, sau, hazaar).
- **FR-4** Fuzzy-match items (with aliases) and customers. Ask a clarification question when a customer is ambiguous, an item is unknown, or a credit bill has no customer.
- **FR-5** Calculate all totals and balances in code with exact money maths. The LLM never calculates.
- **FR-6** Nothing is saved until confirmed. Confirm is idempotent (a double confirm creates one transaction).
- **FR-7** Corrections ("nahi, 3 kilo") edit the pending entry, or the last saved entry when nothing is pending.
- **FR-8** Per-customer balance and ledger, a customer list with balances, a catalog list, and a daily summary.
- **FR-9** Works with no API key through the rule parser. With a key, the LLM is tried first and any failure falls back to the rule parser.
- **FR-10** Seed 20 catalog items and 5 customers (two named Ramesh) on first start.
- **FR-11** Interactive API docs available at `/docs`.

## 8. Non-functional requirements

- **NFR-1** `docker compose up` works on a clean machine with no `.env`.
- **NFR-2** Rule-parser responses take under 300 ms; LLM calls time out after `LLM_TIMEOUT_SECONDS`.
- **NFR-3** Money is stored as integer paise and computed with `decimal.Decimal`. No floats in money maths.
- **NFR-4** Every database write for one confirmed entry happens in a single DB transaction.
- **NFR-5** Errors always return JSON in the format defined in `spec.md`, never a stack trace.
- **NFR-6** Log one INFO line per parse: intent, parser used (`llm` or `rule`), and milliseconds.
- **NFR-7** No authentication (single shop, hackathon prototype). Note this in `README.md`.

## 9. Build order

1. Project skeleton, `config.py`, `db.py`, `models.py`, `main.py`, `/health`.
2. `seed.py` and the catalog and customers endpoints.
3. `numbers.py`, `units.py`, `matcher.py`, `billing.py` with their tests.
4. `rule_parser.py` with tests.
5. `ledger.py` (balances, summary) and `speak.py`.
6. `flow.py` and the `/api/parse`, `/api/confirm`, `/api/cancel` endpoints.
7. `llm_parser.py` and `parser_service.py`, with the fallback.
8. Dockerfile, `docker-compose.yml`, `.env.example`, `README.md`.
9. End-to-end tests in `test_flow_api.py`; run the full suite.

## 10. Definition of done

All of these must pass:

- [ ] `docker compose up --build` starts the backend with no `.env`.
- [ ] `GET http://localhost:8000/health` returns `{"status":"ok"}`.
- [ ] `GET /docs` opens the API documentation.
- [ ] `GET /api/catalog` returns 20 items and `GET /api/customers` returns 5 customers.
- [ ] Every example in section 16 of `spec.md` gives the stated result.
- [ ] `docker compose run --rm backend pytest -q` passes with no API key set.
- [ ] The full flow works: parse, confirm, balance query, daily summary.
- [ ] `README.md` has the run steps, env table, API overview and a curl demo.

Local run without Docker (document in README):

```
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest -q
```

## 11. Coding rules

- Keep the code simple and commented. Add a short docstring to every function.
- Type hints everywhere. Pydantic models for every request and response.
- Business logic lives in `services/`. Routers only validate input, call a service, and return the result.
- Pure functions where possible (numbers, units, billing, matching) so they are easy to test.
- Never let the LLM produce prices, totals or balances. It only returns the structured intent.
- Never commit secrets. Never crash when the API key is missing.
- Tests must not call the network. Clear `ANTHROPIC_API_KEY` in test setup.
