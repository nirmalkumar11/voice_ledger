# AGENTS.md: Awaaz Khata

Awaaz Khata is a voice-first billing and credit (udhaar) ledger for kirana shops. It is a hackathon prototype with a hard deadline of 30 Nov, 11:59 pm.

## Read first

Before any task, read these files fully:

1. `requirements.md` (stack, packages, folders, Docker files, build order)
2. `spec.md` (screens, voice flow, data flow, Docker, clean-machine test)
3. `backend/spec.md` and `backend/requirements.md` (the existing backend and its API contract)

## Rules

- The backend already exists. **Do not change its API contract.** Fix backend bugs only when a test proves one.
- Never calculate totals, prices or balances in the frontend. Display what the API returns.
- The app must start with `docker compose up` on a clean machine with **no `.env` and no API key**.
- Never commit secrets. Use `.env.example` with placeholders only.
- Use relative API URLs (`/api/...`). Never hard-code `localhost:8000` in frontend code.
- Follow the build order and priorities in `requirements.md` section 9. Do not spend time on P2 items before P0 and P1 work.
- Keep code simple, commented and readable. No extra libraries beyond those listed in `requirements.md`.

## Working method

1. Write an implementation plan first. Check it against `spec.md`, then build.
2. Verify UI work in the browser at `http://localhost:5173` (dev) or `http://localhost:3000` (Docker). The browser agent cannot use a microphone, so test with the typed input and demo chips.
3. After each block in the build order, run the app and confirm it works before moving on.
4. Before finishing, run `python scripts/smoke_test.py` and the clean-machine checklist in `spec.md` section 9.3.
