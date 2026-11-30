# Awaaz Khata: Frontend, Voice Flow, Docker and Clean-Machine Test Specification

> **For the coding assistant (Antigravity):** read `requirements.md` first (stack, packages, folders, Docker files, build order), then this file. Build exactly what is described. Do not ask questions.
>
> The backend already exists. Its API is summarised in section 6. If anything here conflicts with the backend's own `spec.md`, the backend spec wins for API shapes.

## 1. What you are building

Awaaz Khata is a voice-first billing and credit (udhaar) ledger for kirana shops. The shopkeeper speaks, the app shows a bill preview and reads it back, and the shopkeeper says "haan" to save.

This spec covers:

1. the React frontend (screens and components),
2. the voice flow (speech in, read-back out, hands-free confirm),
3. Docker (backend and frontend start with one command),
4. the clean-machine test (proof that a fresh clone works).

## 2. Rules that must never be broken

- **R1.** The frontend never calculates totals, prices or balances. It shows what the API returns.
- **R2.** Nothing is saved without confirmation. Confirm happens only by the user saying a confirm word or tapping Confirm. Silence never confirms.
- **R3.** The app works with no microphone: typed input and demo chips use the same path as voice.
- **R4.** The app works with no API key. The backend uses its rule parser, and the header says so.
- **R5.** Every request goes to a relative URL (`/api/...`). No hard-coded hosts.
- **R6.** The app never listens while it is speaking (this avoids hearing its own voice).
- **R7.** Every screen is usable on a 360 px wide phone.

## 3. Screens and UI

### 3.1 Layout

A single page, mobile-first, centred with a maximum width of 640 px on desktop. Top to bottom:

1. **Header**: app name "Awaaz Khata", a status badge row, a settings button.
2. **Tabs**: **Bill** (home), **Ledger**, **Summary**.
3. **Tab content.**

### 3.2 Header badges

| Badge | Source | Text |
|---|---|---|
| Connection | `navigator.onLine` and request failures | "Online" or "Offline" |
| AI parser | `GET /health` field `llm_enabled` | "AI parser: on" or "AI parser: key not set (rule mode)" |
| Voice | feature detection | "Voice: ready" or "Voice: not supported, use typed input" |

`/health` is fetched once on load and again every 60 seconds. If it fails, the connection badge shows "Backend unreachable".

### 3.3 Bill tab (home)

From top to bottom:

1. **Message banner**: one line for info, success or error messages. Dismissible, and auto-hides after 6 seconds unless it is an error.
2. **Mic button**: large (at least 96 px), centred. See states below.
3. **Status line** under the mic, for example "Boliye..." (listening), "Soch raha hoon..." (thinking), "Bol raha hoon..." (speaking), or "Mic dabaiye aur boliye" (idle).
4. **Transcript box**: shows the live (interim) transcript while listening, then the final transcript. Greyed while interim.
5. **Assistant text**: the last `speak_text`, shown as text too (it is also read aloud). Wrapped in `aria-live="polite"`.
6. **Card area** (only one card at a time):
   - **Preview card** when a pending entry waits for confirmation,
   - **Clarification card** when the backend asks a question,
   - **Answer card** for a balance query or summary answer.
7. **Typed input**: a text field labelled "Type instead (testing)" with a Send button. Pressing Enter sends.
8. **Demo chips**: a collapsible "Try these" section of tappable phrases (section 3.9).

### 3.4 Mic button states

| State | Look | Tap does |
|---|---|---|
| `idle` | Neutral colour, mic icon | Start listening |
| `listening` | Pulsing red ring, "stop" icon | Stop listening |
| `thinking` | Spinner, disabled | Nothing |
| `speaking` | Speaker icon with animated waves | Stop speaking and start listening (barge-in) |
| `unsupported` | Greyed, disabled, tooltip "Voice needs Chrome or Edge" | Nothing |

Keyboard: the **Space** key toggles the mic when focus is not in a text field.

### 3.5 Preview card

Shown when the backend returns `status: "ok"`.

- Title: "Bill" for `type: bill`, "Udhaar entry" for `credit`, "Payment received" for `payment`.
- Customer line: name, with a "New customer" tag when `is_new` is true. Cash bills without a customer show "Walk-in (cash)".
- Lines table (for bills): item, quantity with unit, unit price, line total. Money uses the Indian grouping format with the ₹ sign (for example ₹1,240).
- Total row, large.
- Payment type badge: "Cash" or "Udhaar" (credit).
- Warnings (from `warnings[]`): an amber line, for example "Unit mismatch: counted in kg".
- If `replaces_transaction_id` is set: an info line "This replaces the previous entry".
- Buttons: **Confirm** (green) and **Cancel** (grey). Both at least 48 px high.
- Hint text: "Bolo 'haan' save karne ke liye, ya 'nahi, 3 kilo' se sudhaar karo."
- While a request is in flight, both buttons are disabled.

### 3.6 Clarification card

Shown when the backend returns `status: "needs_clarification"`.

- The question text, large.
- If `options[]` exists, one button per option. Tapping a button sends that option text through the normal transcript path.
- Hint: "Bolkar bhi jawab de sakte hain."
- A Cancel button.

### 3.7 Answer card

Shown for `status: "answer"`.

- `query_balance`: customer name and balance. Balance above 0 reads "₹X baaki hai", 0 reads "Kuch baaki nahi", below 0 reads "₹X advance".
- `daily_summary`: the four numbers and the top items (the same view as the Summary tab, compact).

An answer card does not clear a pending preview. If a preview was showing, it stays above the answer card.

### 3.8 Ledger tab

1. On open, `GET /api/customers` and show a list: name, phone, balance. Balance above 0 is shown in a warm colour with "baaki", zero is muted.
2. Tapping a customer calls `GET /api/ledger/{id}` and shows:
   - the customer name and balance as a header,
   - a table: date (formatted for India, 12-hour time), description, `credit_added` as "+₹X", `payment_received` as "−₹X", `running_balance`,
   - a Back button.
3. Empty states: "Abhi koi customer nahi" and "Abhi koi entry nahi".
4. The list is fetched again after every confirmed entry.

### 3.9 Summary tab

1. On open, `GET /api/summary/today`.
2. Four cards: **Total sales**, **Cash sales**, **Credit given**, **Payments received**. Also "Bills: N".
3. A "Top items" list (up to 3): item, quantity with unit, revenue.
4. Buttons: **Refresh** and **Read aloud** (speaks the `speak_text` from the response).
5. Fetched again after every confirmed entry.

### 3.10 Demo chips

A collapsible "Try these" list. Tapping a chip sends its text as a typed transcript. Chips (in order):

1. `Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar`
2. `2 kilo chawal aur ek Parle-G`
3. `Sunita ke khate mein 340 likh do`
4. `Sunita ne 200 diye`
5. `Sunita ka kitna baaki hai`
6. `Ramesh ko 1 kilo atta udhaar`
7. `Aaj ka hisaab`

When a preview is waiting, also show quick-reply chips: `haan`, `nahi`, `nahi, 3 kilo`.

### 3.11 Settings panel

A popover from the gear button. Saved in `localStorage` under the key `awaaz_settings`.

| Setting | Options | Default |
|---|---|---|
| Mic language | Hindi (`hi-IN`), English India (`en-IN`) | `hi-IN` |
| Reply language | Hinglish (`hinglish`), English (`en`) | `hinglish` |
| Voice replies | on or off | on |
| Auto-listen after a question | on or off | on |

### 3.12 Messages (Hinglish UI text)

| Situation | Text |
|---|---|
| Idle prompt | "Mic dabaiye aur boliye" |
| Nothing heard | "Kuch sunai nahi diya. Dobara try karein." |
| Mic permission denied | "Mic ki permission band hai. Address bar me mic allow karein aur dobara try karein." |
| No mic found | "Mic nahi mila. Neeche type karke bhi bol sakte hain." |
| Voice service needs internet | "Voice ke liye internet chahiye. Neeche type karke try karein." |
| Server unreachable | "Server se connect nahi ho paya. Thodi der me dobara try karein." |
| Saved | "Save ho gaya" |
| Cancelled | "Cancel kar diya" |
| Unsupported browser | "Voice input ke liye Chrome ya Edge use karein. Aap type bhi kar sakte hain." |

## 4. Voice flow

### 4.1 Overview

```
tap mic / Space
   v
LISTENING --(final transcript)--> THINKING --(API response)--> SPEAKING --(speech ended)--> next
   |                                  |                              |
   | no speech / error                | network error                | tap mic (barge-in)
   v                                  v                              v
 IDLE (with message)               IDLE (with message)          LISTENING

next = LISTENING   if response.status is "ok" or "needs_clarification" and auto-listen is on
next = IDLE        otherwise (confirmed, cancelled, answer, error)
```

The auto-listen after a preview is the heart of the product. The shopkeeper says an order, hears "Total 270 rupaye, udhaar. Sahi hai?", and simply says "haan" with no tap.

### 4.2 Speech recognition (`useSpeechRecognition.js`)

- Feature detection: `window.SpeechRecognition || window.webkitSpeechRecognition`. If neither exists, the hook reports `supported: false`.
- Configuration: `lang` from settings (`hi-IN` default), `interimResults = true`, `continuous = false`, `maxAlternatives = 1`.
- `onresult`: update the interim transcript on every event. When a result has `isFinal`, take its first alternative, trim it, and pass it to the flow.
- `onend`: if no final transcript arrived, return to `idle` with "Kuch sunai nahi diya."
- Silence timeout: if listening was started automatically and nothing is heard within 8 seconds, call `stop()` and return to `idle`. The preview card and its buttons stay visible.
- Create one recognition instance at a time. Wrap `start()` in try/catch, because it throws `InvalidStateError` if it is already running.
- Error mapping:

| `event.error` | Behaviour |
|---|---|
| `no-speech` | Message "Kuch sunai nahi diya", back to `idle` |
| `audio-capture` | Message "Mic nahi mila", back to `idle` |
| `not-allowed`, `service-not-allowed` | Message "Mic ki permission band hai...", disable auto-listen for this session |
| `network` | Message "Voice ke liye internet chahiye...", back to `idle` |
| `language-not-supported` | Retry once with `en-IN` |
| `aborted` | Ignore (user tapped stop) |

### 4.3 Speech synthesis (`useSpeechSynthesis.js`)

- Feature detection: `window.speechSynthesis`. If missing, skip speaking and rely on the on-screen text.
- Voices load late in Chrome. Read `getVoices()` on mount and again on the `voiceschanged` event.
- Voice choice:
  - reply language `hinglish` (replies are Roman-script Hindi): prefer a voice with lang `en-IN`, then `hi-IN`, then any `en*` voice, then the browser default;
  - reply language `en`: prefer `en-IN`, then `en-GB`, then any `en*` voice.
- Settings of the utterance: `rate = 0.95`, `pitch = 1`, `lang` set to the chosen voice's lang.
- `speak(text)` returns a promise that resolves on `onend` or `onerror`. Call `speechSynthesis.cancel()` before every new utterance.
- Chrome sometimes never fires `onend` on long text. Add a safety timeout of `max(4000, text.length * 90)` milliseconds that resolves the promise anyway.
- After the promise resolves, wait 300 ms before starting recognition (R6).
- If "Voice replies" is off, skip speaking and resolve immediately.

### 4.3.1 Known variability

The quality of Hindi and Hinglish voices depends on the device and browser. This is the least predictable part of the app. Test on the machine used for the demo video, and if the voice sounds wrong, switch the reply language setting to English or change the voice preference.

### 4.4 The voice state machine (`useVoiceFlow.js`)

This hook owns the phase (`idle`, `listening`, `thinking`, `speaking`), the transcript handling and every API call for the Bill tab.

**`handleTranscript(text)`**

1. Ignore empty text.
2. Set `lastTranscript`, set phase `thinking`.
3. Call `POST /api/parse` with `{transcript: text, pending_id: state.pendingId, reply_lang: settings.replyLang}`.
4. Handle the response by status:

| `status` | State changes | Speak | Next |
|---|---|---|---|
| `ok` | store `pending_id`, `preview`; clear `clarification` | `speak_text` | `listening` if auto-listen is on |
| `needs_clarification` | store `pending_id`, `clarification`; clear `preview` | `speak_text` | `listening` if auto-listen is on |
| `confirmed` | clear pending, preview, clarification; success banner; refetch customers and summary | `speak_text` | `idle` |
| `cancelled` | clear pending, preview, clarification; info banner | `speak_text` | `idle` |
| `answer` | store `answer`; keep any pending preview | `speak_text` | `idle` |
| `error` | error banner with `message`; if `code` is `unclear_answer`, clear pending | `speak_text` | `idle` |

5. If the response contains `note: "pending_expired"`, clear the pending state and show an info banner.
6. On a network error (no response, or timeout after 15 seconds), show "Server se connect nahi ho paya...", set phase `idle`, and keep the pending state unchanged.

**Buttons**

- **Confirm** calls `POST /api/confirm {pending_id}` and handles the response exactly like a `confirmed` status.
- **Cancel** calls `POST /api/cancel {pending_id}` and handles it like `cancelled`.
- A `404` or `410` from either call clears the pending state and shows "Woh entry purani ho gayi, dobara boliye."
- A `409` (the pending entry is still a clarification) shows "Pehle sawaal ka jawab dijiye."
- Buttons and the mic are disabled while any request is in flight, so no double submit.

**Barge-in:** tapping the mic while speaking calls `speechSynthesis.cancel()` and starts listening.

**Typed input and chips:** call `handleTranscript(text)` directly. They behave exactly like voice, except that no auto-listen starts after a typed message unless the user has used the mic in this session.

### 4.5 Voice scenarios (what the user experiences)

| # | User says or does | App does |
|---|---|---|
| 1 | "Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar" | Shows the preview (₹270, Udhaar), says "Ramesh Sharma ko 2 kilo Chawal, 1 litre Tel. Total 270 rupaye, udhaar. Sahi hai?", then listens |
| 2 | "haan" | Saves, says "Theek hai, save ho gaya. Ramesh Sharma ka baaki ab 270 rupaye hai." Preview clears, then idle |
| 3 | "2 kilo chawal" then "nahi, 3 kilo" | Preview updates to 3 kg, ₹180, same pending entry, reads it back, listens |
| 4 | "Ramesh ko 1 kilo atta udhaar" | Clarification card "Ramesh Sharma ya Ramesh Kumar?", asks aloud, listens |
| 5 | "Ramesh Sharma" or taps an option | Preview appears |
| 6 | "kurkure 2 packet" | Asks "Kurkure ka rate kya hai?" and listens. User says "20 rupaye" and gets a preview with ₹40 |
| 7 | "nahi" (alone) while a preview waits | Cancels, says "Theek hai, cancel kar diya." |
| 8 | "Sunita ka kitna baaki hai" | Answer card with the balance, spoken, then idle |
| 9 | "aaj ka hisaab" | Answer card with the summary, spoken, then idle |
| 10 | Says nothing for 8 seconds after a preview | Stops listening. Preview and buttons stay. No save |
| 11 | Mic blocked in the browser | Message with instructions. Typed input still works |
| 12 | Network drops during parse | Error banner. Pending state kept, user can retry |

## 5. Data flow

### 5.1 Overview

```
Mic (browser Web Speech API) or typed text or chip
   |
   v
useVoiceFlow.handleTranscript(text)
   |  POST /api/parse {transcript, pending_id?, reply_lang}
   v
nginx (Docker) or Vite proxy (dev)  --->  FastAPI backend
   |                                          |
   |   {status, preview | question | answer | transaction, speak_text, pending_id}
   v
reducer updates state  --->  cards re-render
   |
   v
useSpeechSynthesis.speak(speak_text)  --->  speech ends  --->  auto-listen (if status is ok or needs_clarification)
```

### 5.2 State (`state.js`)

One reducer holds all UI state:

```js
{
  tab: "bill",                 // "bill" | "ledger" | "summary"
  phase: "idle",               // "idle" | "listening" | "thinking" | "speaking"
  interim: "",                 // live transcript while listening
  lastTranscript: "",
  pendingId: null,
  preview: null,               // preview object from the API
  clarification: null,         // { question, options }
  answer: null,                // answer object from the API
  lastSpeak: "",               // last speak_text
  banner: null,                // { type: "info"|"success"|"error", text }
  settings: { micLang, replyLang, voiceReplies, autoListen },
  online: true,
  health: { ok: false, llmEnabled: false },
  customers: [],
  summary: null,
  ledger: null                 // { customer, balance, entries }
}
```

### 5.3 When each endpoint is called

| Trigger | Call |
|---|---|
| App load and every 60 s | `GET /health` |
| Transcript, typed text, chip, or option tap | `POST /api/parse` |
| Confirm button | `POST /api/confirm` |
| Cancel button | `POST /api/cancel` |
| Ledger tab opens, and after a confirmed entry | `GET /api/customers` |
| Customer tapped | `GET /api/ledger/{id}` |
| Summary tab opens, and after a confirmed entry | `GET /api/summary/today` |

### 5.4 `api.js`

- One axios instance with `baseURL = import.meta.env.VITE_API_BASE || ""` and `timeout = 15000`.
- Functions: `health()`, `parse(transcript, pendingId, replyLang)`, `confirm(pendingId)`, `cancel(pendingId)`, `customers()`, `ledger(id)`, `summaryToday()`.
- If a response has a body with `status: "error"`, return the body as normal data (the flow handles it). For network failures, throw an error with `network: true`. For HTTP `404`, `409` and `410`, throw an error carrying `httpStatus` and the body.

### 5.5 Formatting (`utils/format.js`)

- Money: `toLocaleString("en-IN")` with a ₹ prefix, up to 2 decimals, no trailing `.00`.
- Quantity: drop trailing zeros (`2.0` becomes `2`, `1.50` becomes `1.5`), then the unit.
- Dates: `toLocaleString("en-IN", { timeZone: "Asia/Kolkata", hour12: true })`.

## 6. API contract used

Summary only. The backend `spec.md` is the source of truth.

| Endpoint | Request | Response statuses |
|---|---|---|
| `POST /api/parse` | `{transcript, pending_id?, reply_lang?}` | `ok`, `needs_clarification`, `confirmed`, `cancelled`, `answer`, `error` |
| `POST /api/confirm` | `{pending_id}` | `confirmed`, or HTTP 404, 409, 410 |
| `POST /api/cancel` | `{pending_id}` | `cancelled`, or HTTP 404 |
| `GET /api/customers` | none | list with `balance` |
| `GET /api/ledger/{id}` | none | `{customer, balance, entries[]}` |
| `GET /api/summary/today` | none | summary object with `speak_text` |
| `GET /health` | none | `{status, llm_enabled}` |

## 7. Docker and networking

### 7.1 Services

| Service | Image | Host port | Notes |
|---|---|---|---|
| `backend` | built from `./backend` | `8000` | SQLite file on the named volume `awaaz_data` mounted at `/data` |
| `frontend` | built from `./frontend` (Node 20 build, then nginx) | `3000` | Serves the built app and proxies `/api/` and `/health` to `backend:8000` |

The frontend starts only after the backend healthcheck passes (`depends_on` with `condition: service_healthy`).

### 7.2 Why one origin

The browser only talks to `http://localhost:3000`. nginx forwards `/api/` and `/health` to the backend. This avoids CORS problems and means the frontend needs no backend address.

### 7.3 Microphone and secure context

Browsers allow the microphone only on a **secure context**: `https://` or `http://localhost`. This means:

- `http://localhost:3000` works for voice.
- Opening the app by LAN IP (for example `http://192.168.1.5:3000`) will not allow the mic. Typed input still works.
- A public live link must be served over HTTPS to support voice.

Chrome's speech recognition sends audio to Google's service, so it needs an internet connection. Document this in `README.md` and in the deck's dependency section as an availability risk, with typed input as the fallback.

### 7.4 Data persistence

The database lives on the `awaaz_data` volume. `docker compose down` keeps it. `docker compose down -v` deletes it, which resets the shop to the seed data. Reset before recording the demo video.

## 8. Smoke test (`scripts/smoke_test.py`)

A single Python file using only the standard library (`urllib`, `json`, `sys`, `argparse`), so it runs on any machine with Python 3 and nothing installed.

**Usage:** `python scripts/smoke_test.py [--base http://localhost:3000]`

The default base is the frontend URL, so the nginx proxy is tested too.

**Steps.** Each prints `PASS` or `FAIL` with a reason; the script exits with code 1 if any fails.

1. `GET /` returns HTML containing "Awaaz Khata".
2. `GET /health` returns `status: "ok"`. Print `llm_enabled`.
3. `GET /api/catalog` returns 20 items.
4. `GET /api/customers` returns at least 5 customers. Remember Sunita Devi's current balance.
5. `POST /api/parse` with `Sunita ke khate mein 340 likh do` returns `ok`, preview `total` equal to 340, and a `pending_id`.
6. `POST /api/confirm` with that `pending_id` returns `confirmed`.
7. Confirm the same `pending_id` again and check that it returns `confirmed` with the same transaction id (idempotent).
8. `POST /api/parse` with `Sunita ka kitna baaki hai` returns `answer`, with a balance equal to the remembered balance plus 340.
9. `POST /api/parse` with `Ramesh ko 1 kilo atta udhaar` returns `needs_clarification` with two options. Then `POST /api/cancel` for its `pending_id`.
10. `GET /api/summary/today` returns a numeric `total_sales` that is at least 340.

Print a final line: `ALL CHECKS PASSED` or `N CHECKS FAILED`.

## 9. Clean-machine test

**Purpose:** prove that a stranger can clone the public repo and run it with no setup, no `.env` and no API key. This is the most likely thing to fail on submission, so it comes before the demo video.

### 9.1 Environment

Use the cleanest environment you can get, in this order of preference: another computer, a fresh VM, a friend's laptop, or GitHub Codespaces. If you only have your own machine, simulate a clean state:

```
docker compose down -v --rmi all --remove-orphans
docker builder prune -af
```

then clone into a **new empty folder**.

### 9.2 Procedure

1. `git clone <public https repo URL>`. Use the HTTPS URL, with no login, to prove the repo is public.
2. `cd` into the folder. Confirm there is **no `.env`** file. Do not create one.
3. `docker compose build --no-cache`, then `docker compose up`. Write down how long it takes from clone to the backend being healthy.
4. In a second terminal run `python scripts/smoke_test.py`.
5. Open `http://localhost:3000` in Chrome and check the items in 9.3.
6. `docker compose run --rm backend pytest -q` passes.
7. `docker compose down`, then `docker compose up` again. Data from step 4 is still present (volume persists). Then `docker compose down -v` and `up` again: data is reset to seed.
8. Port conflict check: run `FRONTEND_PORT=3100 BACKEND_PORT=8100 docker compose up` (on Windows PowerShell set the variables first) and open `http://localhost:3100`.

### 9.3 Checklist

| # | Check | Pass when |
|---|---|---|
| 1 | Repo is public | Opens in a private browser window without login |
| 2 | No secrets | `git grep -n "sk-ant"` is empty and `git ls-files` does not list `.env` |
| 3 | Starts with no `.env` | `docker compose up` reaches both services running |
| 4 | Main screen | `http://localhost:3000` shows the Bill tab |
| 5 | No-key behaviour | Header shows "AI parser: key not set (rule mode)", and nothing crashes |
| 6 | Demo chips | All 7 chips work end to end |
| 7 | Confirm flow | A bill is previewed, confirmed, and visible in Ledger and Summary |
| 8 | Smoke test | `ALL CHECKS PASSED` |
| 9 | Backend tests | `pytest -q` passes inside the container |
| 10 | Voice in Chrome | Mic permission asked once, demo script (section 10) works |
| 11 | Persistence | Data survives `down` and `up`, resets after `down -v` |
| 12 | Ports | Works with custom `FRONTEND_PORT` and `BACKEND_PORT` |
| 13 | Docs | The README commands, copied exactly, work |

### 9.4 If something fails

Fix it, commit, push, then **repeat from step 1 in a new folder**. A fix that was only tested on top of the old state does not count.

Record the final measured start time in `README.md` ("Starts in about N minutes on first run").

## 10. Demo script (for the 3-minute video)

Reset the data first (`docker compose down -v`, then `up`). Record the screen with audio. Target 2 minutes 30 seconds.

| Time | Show | Say or do |
|---|---|---|
| 0:00 | Title and the problem in one line | "12 million kirana owners run credit from notebooks. Apps need typing. Awaaz Khata needs only a voice." |
| 0:15 | Terminal: `docker compose up` ready, then the app | One command, no keys |
| 0:30 | Voice bill on credit | "Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar". Show the preview and read-back |
| 0:55 | Confirm | "haan". Show the saved message and updated balance |
| 1:10 | Correction | "2 kilo chawal", then "nahi, 3 kilo". Show the updated total |
| 1:30 | Ambiguity | "Ramesh ko 1 kilo atta udhaar". Show the clarification question, answer "Ramesh Kumar" |
| 1:50 | Balance query | "Sunita ka kitna baaki hai" (add a payment first if the balance is zero) |
| 2:05 | Daily summary | "Aaj ka hisaab". Show the Summary tab |
| 2:20 | Ledger tab, then a quick look at the code or the README | Mention the rule parser fallback and that totals are computed in code |
| 2:35 | Closing line | "Awaaz Khata: bolo, bill ban jaye" |

Check the video length is under 3:00 before uploading to YouTube (public or unlisted).

## 11. Acceptance criteria

The work is complete when all of these hold:

- [ ] Every row of the voice scenario table (section 4.5) behaves as described, using voice in Chrome.
- [ ] The same scenarios work with typed input and chips, with no microphone.
- [ ] Mic denied, unsupported browser, and server unreachable each show the right message and leave the app usable.
- [ ] No double submit: Confirm cannot be pressed twice while a request is running.
- [ ] The app never listens while it speaks.
- [ ] `docker compose up --build` works from a fresh clone with no `.env`, and the clean-machine checklist (section 9.3) passes.
- [ ] `python scripts/smoke_test.py` prints `ALL CHECKS PASSED`.
- [ ] The 360 px wide layout has no horizontal scrolling.
- [ ] All UI is in English
