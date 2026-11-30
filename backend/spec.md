# Awaaz Khata: Backend Specification

> **For the coding assistant:** read `requirements.md` first (stack, packages, folders, Docker), then this file. Build exactly what is described here. Do not ask questions. Where something is unspecified, choose the simplest option and note it in `README.md`.

## 1. What the backend does

Awaaz Khata is a voice-first billing and credit (udhaar) ledger for kirana shops. The browser captures speech and sends the **transcript text** to this backend. The backend:

1. understands the sentence (intent, customer, items, amounts),
2. matches names against the shop's catalog and customers,
3. calculates totals in code,
4. returns a preview and a sentence to be read aloud,
5. saves only after the shopkeeper confirms.

Audio never reaches the backend.

## 2. Scope

**In scope:** billing (cash and credit), flat credit entries, payments received, balance queries, daily summary, corrections, clarification questions, catalog and customer management, rule-based parser, optional LLM parser.

**Out of scope:** authentication, multiple shops, GST or tax, stock tracking, partial payment on a bill, WhatsApp sending, the frontend.

## 3. Rules that must never be broken

- **R1.** The LLM only converts a sentence to a structured intent. Matching, prices, totals and balances are computed by code.
- **R2.** The app works fully with no API key, using the rule parser.
- **R3.** Nothing is written to the ledger until the user confirms.
- **R4.** Confirm is idempotent: confirming the same pending entry twice creates one transaction.
- **R5.** Money is stored as integer paise and computed with `Decimal`. The API shows rupees as numbers with at most 2 decimals.
- **R6.** The same logic works for Roman text (`chawal`) and Devanagari text (`चावल`), because browser speech recognition for `hi-IN` usually returns Devanagari.
- **R7.** User-level problems ("did not understand", "customer not found") return HTTP 200 with `status: "error"` and a `speak_text`. HTTP error codes are only for broken requests.

## 4. Components

| Component | Responsibility |
|---|---|
| `routers/*` | HTTP only: validate input, call a service, return the response |
| `flow.py` | Dialogue manager. Owns the pending-entry state machine and decides what each transcript means |
| `parser_service.py` | Tries the LLM parser if a key is set, otherwise or on any failure uses the rule parser |
| `llm_parser.py` | Calls the Anthropic API and validates the JSON it returns |
| `rule_parser.py` | Keyword and pattern parser with no network use |
| `numbers.py`, `units.py` | Number words and units, in Roman and Devanagari script |
| `matcher.py` | Fuzzy matching of customers and items |
| `billing.py` | Line totals and bill totals in paise |
| `ledger.py` | Balances, ledger rows, daily summary |
| `speak.py` | Builds `speak_text` in Hinglish or English |

## 5. Data flow

### 5.1 Overview

```
Browser (mic -> transcript text)
   |  POST /api/parse {transcript, pending_id?, reply_lang?}
   v
routers/parse.py
   v
flow.py (dialogue manager)
   |- pending_id given and still valid?
   |     confirm words      -> save transaction        -> "confirmed"
   |     cancel words       -> discard                 -> "cancelled"
   |     clarification wait -> read the answer, resume at (3)
   |     starts with "nahi" + content -> correction    -> apply override, resume at (4)
   |     anything else      -> supersede pending, treat as a new command
   v
(1) parser_service -> LLM parser (if key set) or rule parser    => ParsedIntent
(2) read-only intent? (query_balance, daily_summary) -> ledger.py -> answer -> response
(3) matcher.py: resolve customer and items against the database
        ambiguous or unknown -> store pending (awaiting_clarification) -> question
(4) billing.py: unit conversion, line totals, bill total (paise)
(5) flow.py: store pending (awaiting_confirmation), build preview
(6) speak.py: speak_text
   v
Response {status, pending_id, preview, speak_text, ...}
   |
Browser speaks speak_text; user says "haan"
   |  POST /api/parse {transcript:"haan", pending_id}   (or POST /api/confirm)
   v
flow.py: one DB transaction -> insert transaction (and void the replaced one if any)
   v
Response {status:"confirmed", transaction, balance_after, speak_text}
```

### 5.2 Step by step: a new write command

Example: `"Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar"`

1. Router receives `{transcript}` and calls `flow.handle(transcript, pending_id=None)`.
2. `parser_service` returns a `ParsedIntent`: `create_bill`, customer "Ramesh Sharma", two items, `payment_type: credit`.
3. `matcher` resolves the customer to a row and each item to a catalog row. If something is ambiguous or unknown, go to section 8 (clarification).
4. `billing` converts units to catalog units, computes each line total and the bill total.
5. `flow` saves a `pending_actions` row (status `awaiting_confirmation`, `draft` JSON, expiry) and builds the preview.
6. `speak` builds `speak_text`, for example `"Ramesh Sharma ko 2 kilo Chawal, 1 litre Tel. Total 270 rupaye, udhaar. Sahi hai?"`
7. Response is returned with `status: "ok"` and a `pending_id`.

### 5.3 Step by step: confirm, cancel, correct, clarify

When `pending_id` is sent with a transcript, `flow` first loads the pending row. If it is missing or expired, the request is handled as a new command and the response includes `"note": "pending_expired"`.

| Pending state | Transcript means | Action | Next state |
|---|---|---|---|
| `awaiting_confirmation` | confirm word | Write the transaction in one DB transaction | `confirmed` |
| `awaiting_confirmation` | cancel word (alone) | Discard | `cancelled` |
| `awaiting_confirmation` | starts with a negation plus content ("nahi, 3 kilo") | Apply correction (section 10), recompute, new preview | `awaiting_confirmation` (same `pending_id`) |
| `awaiting_confirmation` | anything else | Mark old pending `superseded`, handle as a new command | new pending |
| `awaiting_clarification` | an answer to the question | Apply the answer (section 8), continue the pipeline | `awaiting_clarification` again or `awaiting_confirmation` |
| `awaiting_clarification` | cancel word | Discard | `cancelled` |

**Confirm words:** haan, ha, han, haa, yes, yeah, ok, okay, sahi, theek, thik, theek hai, kar do, save, confirm, हाँ, हां, जी, सही, ठीक, ठीक है, कर दो.

**Cancel words (only when the whole utterance is a cancel):** nahi, no, cancel, rehne do, mat karo, chhodo, नहीं, रहने दो, मत करो, कैंसिल, छोड़ो.

**Negation prefixes that start a correction:** nahi, no, galat, actually, change, नहीं, गलत. A correction is a negation prefix followed by content such as a number, item, customer or payment type.

### 5.4 Read-only intents

`query_balance` and `daily_summary` need no confirmation. `flow` calls `ledger.py`, builds the answer and returns `status: "answer"` with no `pending_id`. If a pending entry exists when one of these arrives, the pending entry is left untouched.

## 6. Intents

| Intent | Example | Needs confirmation | Result |
|---|---|---|---|
| `create_bill` | "Ramesh ko 2 kilo chawal udhaar" | Yes | Transaction type `bill` |
| `add_credit` | "Sunita ke khate mein 340 likh do" | Yes | Transaction type `credit` (flat amount, no items) |
| `record_payment` | "Sunita ne 200 diye" | Yes | Transaction type `payment` |
| `query_balance` | "Sunita ka kitna baaki hai?" | No | Spoken balance |
| `daily_summary` | "Aaj ka hisaab" | No | Spoken summary |
| `correct_last` | "nahi, 3 kilo" or "pichla entry 500 kar do" | Yes | New pending that replaces the entry |
| `confirm` / `cancel` | "haan" / "nahi" | n/a | Only meaningful when `pending_id` is sent |
| `unknown` | anything else | n/a | `status: "error"`, "Samajh nahi aaya, dobara boliye." |

## 7. Parsing

### 7.1 ParsedIntent (shared by both parsers)

```json
{
  "intent": "create_bill",
  "customer": "Ramesh Sharma",
  "items": [
    {"name": "chawal", "qty": 2, "unit": "kg"},
    {"name": "tel", "qty": 1, "unit": "l"}
  ],
  "payment_type": "credit",
  "amount": null
}
```

- `intent`: one of the intents in section 6.
- `customer`: spoken name or `null`.
- `items[]`: `name` (spoken or catalog name, may be `null` only for corrections), `qty` (number or `null`), `unit` (normalized unit or `null`).
- `payment_type`: `"cash"`, `"credit"` or `null`.
- `amount`: a spoken rupee amount (for `add_credit`, `record_payment`, or a correction), else `null`. This is a number the user said, never a calculated one.

The schema has no price or total fields. Validate every parser output with Pydantic.

### 7.2 Parser selection (`parser_service.py`)

1. If `ANTHROPIC_API_KEY` is set (and not a placeholder), call the LLM parser.
2. If the call raises, times out, or returns JSON that fails validation, use the rule parser.
3. If no key is set, use the rule parser.
4. Return the parser used (`"llm"` or `"rule"`) in the response as `parser_used`.

### 7.3 LLM parser (`llm_parser.py`)

- Uses the `anthropic` package, model from `MODEL_NAME`, `temperature=0`, `max_tokens=400`, timeout `LLM_TIMEOUT_SECONDS`.
- System prompt (use this meaning): *"You convert a shopkeeper's spoken sentence (Hindi, Hinglish or English, Roman or Devanagari) into one JSON object matching the given schema. Output JSON only, no prose, no code fences. Never calculate prices or totals. Prefer names from the provided catalog and customer lists when they clearly match; otherwise copy the spoken word. Numbers must be JSON numbers. If the sentence is not a shop command, use intent 'unknown'."*
- User message contains the transcript, the catalog item names, the customer names, and whether a pending entry exists.
- Strip any code fences, `json.loads`, then validate with Pydantic.

### 7.4 Rule parser (`rule_parser.py`)

**Preprocessing:** Unicode NFC, lowercase, convert Devanagari digits (०-९) to 0-9, remove punctuation (`, . ? ! ।`), collapse spaces, split into tokens.

**Intent detection (first match wins):**

1. **Payment** if the text has a payment word (`diye`, `diya`, `jama`, `chuka`, `chukaya`, `de gaya`, `de gayi`, `paid`, `received`, `payment`, `दिए`, `दिया`, `जमा`, `चुका`, `मिले`) together with a number and a customer.
2. **Balance query** if it has a balance word (`baaki`, `bakaya`, `balance`, `kitna dena`, `owe`, `बाकी`, `बकाया`, `हिसाब`) and a customer is found.
3. **Daily summary** if it has `aaj`, `today`, `summary`, `bikri`, `hisaab`, `आज`, `बिक्री`, `हिसाब` and no customer is found.
4. **Flat credit** if it has `khate`, `khata`, `likh do`, `udhaar`, `credit`, `खाते`, `लिख` and a customer and a number, but **no catalog item** is found.
5. **Bill** if at least one catalog item is found.
6. **Correction** (only when a pending entry exists or the text contains `pichla`, `last`, `previous`, `पिछला`) if the text starts with a negation prefix and has content.
7. Otherwise `unknown`.

**Payment type:** `credit` if the text has `udhaar`, `udhar`, `credit`, `khate`, `उधार`, `खाते`; otherwise `cash`.

**Customer extraction:** first fuzzy-match every 1 to 3 token window against customer names and aliases (section 8). If nothing matches but the text has the pattern `<1-3 tokens> ko|ke|ne|ka|ki` (or `को|के|ने|का|की`) and those tokens are not a catalog item, treat them as a **new customer name** (title-case Roman names; keep Devanagari as is). Remove the customer span from the text before matching items.

**Item extraction:** slide a 1 to 3 token window over the remaining text and fuzzy-match against catalog names and aliases (section 8). For each match, the quantity is the closest number to the **left** of the item (optionally followed by a unit, as in "2 kilo chawal"), otherwise the closest number on the **right** ("chawal 2 kilo"). Default quantity is 1 with the catalog unit.

**Amount extraction (for `add_credit`, `record_payment`):** the number next to `rupaye`, `rupees`, `rs`, `₹`, `रुपये`, otherwise the only number in the text that is not attached to a unit.

### 7.5 Numbers (`numbers.py`)

Digits are the normal case, because speech recognition mostly returns digits. Number words are a fallback and must support:

| Words | Value |
|---|---|
| ek, do, teen, char, paanch/panch, chhe/chhah, saat, aath, nau, das | 1 to 10 |
| bees, tees, chalis, pachas, saath, sattar, assi, nabbe | 20, 30, 40, 50, 60, 70, 80, 90 |
| sau, hazaar/hajar | 100, 1000 |
| dedh, dhai/dhaai/adhai | 1.5, 2.5 |
| aadha/adha | 0.5 |
| sava/sawa | 1.25 alone; `sava N` = N + 0.25 |
| paune | 0.75 alone; `paune N` = N − 0.25 |
| saade/sade `N` | N + 0.5 |
| एक, दो, तीन, चार, पांच/पाँच, छह, सात, आठ, नौ, दस, बीस, तीस, चालीस, पचास, साठ, सत्तर, अस्सी, नब्बे, सौ, हज़ार/हजार, डेढ़/डेढ, ढाई, आधा, सवा, पौने, साढ़े | same as above |

Compound rules: `N sau` = N × 100 (`dhai sau` = 250, `paanch sau` = 500); `N sau M` = N × 100 + M (`teen sau pachas` = 350); `N hazaar` = N × 1000.

Also parse plain digits and decimals (`2`, `2.5`, `1,200`).

### 7.6 Units (`units.py`)

| Spoken | Normalized |
|---|---|
| kilo, kg, kilogram, किलो | `kg` |
| gram, gm, g, ग्राम | `g` |
| litre, liter, ltr, l, लीटर | `l` |
| ml, millilitre, मिली | `ml` |
| packet, pkt, पैकेट | `packet` |
| piece, pcs, pc, नग, पीस | `piece` |
| dozen, दर्जन | `dozen` (= 12 `piece`) |

**Conversion to the catalog unit:** `g` to `kg` divides by 1000; `ml` to `l` divides by 1000; `dozen` to `piece` multiplies by 12. If the spoken unit cannot convert to the catalog unit (for example "2 packet chawal" where chawal is in `kg`), use the number in the catalog unit and add `"unit_mismatch"` to the preview's `warnings`.

## 8. Matching and clarification

### 8.1 Matching (`matcher.py`)

- Compare lowercase text with names and aliases using `rapidfuzz` (`fuzz.WRatio` for items, `fuzz.token_set_ratio` for customers).
- Accept a match only if the score is at least `FUZZY_THRESHOLD` (default 80).
- Take the best-scoring item for each window; prefer longer windows when scores tie.
- A matched span cannot be reused by another match.

### 8.2 Customer resolution

| Situation | Behaviour |
|---|---|
| One customer scores at or above the threshold and no other is within 5 points | Use that customer |
| Two or more customers within 5 points of the top score (for example "Ramesh" with Ramesh Sharma and Ramesh Kumar) | Clarification `customer_choice` |
| No match, and the text has a customer-name pattern | New customer (`is_new: true`). The row is created only when the entry is confirmed |
| Intent is `create_bill` with `payment_type: credit` and no customer is given | Clarification `customer_missing` |
| `create_bill` with cash and no customer | Allowed. Customer is `null` |
| `record_payment` or `query_balance` with an unknown customer | `status: "error"`, code `customer_not_found` |

### 8.3 Item resolution

| Situation | Behaviour |
|---|---|
| Item matches the catalog | Use the catalog name, unit and price |
| Item is not in the catalog | Clarification `item_price`: "Kurkure ka rate kya hai?" |

### 8.4 Clarification flow

A clarification is stored as a pending row with status `awaiting_clarification`, the partial draft, and a `clarification` object `{type, question, options?}`. The response is:

```json
{
  "status": "needs_clarification",
  "pending_id": "p_8f2a",
  "question": "Ramesh Sharma ya Ramesh Kumar?",
  "options": ["Ramesh Sharma", "Ramesh Kumar"],
  "speak_text": "Ramesh Sharma ya Ramesh Kumar?"
}
```

The next request (`pending_id` plus transcript) is read as the answer:

| Type | How the answer is read |
|---|---|
| `customer_choice` | Fuzzy-match the answer against the options; also accept "pehla/first/1/पहला" and "doosra/second/2/दूसरा" |
| `customer_missing` | Fuzzy-match against customers; if no match, treat as a new customer name |
| `item_price` | Extract the number (digits or words). The item is added to the catalog (`name` as spoken, unit from the spoken unit or `piece`, price from the answer), then the pipeline continues. If several items are unknown, ask one at a time |

If the answer cannot be read, repeat the question once with the same options. Do not loop more than twice; after that, return `status: "error"` and discard the pending entry.

## 9. Billing and ledger rules

### 9.1 Money (`billing.py`)

- Store prices and amounts as integer paise (`price_paise`).
- `line_total_paise = round_half_up(qty_in_catalog_unit × price_paise)`, using `Decimal` and `ROUND_HALF_UP`.
- `total_paise = sum(line_total_paise)`.
- API values are rupees: `paise / 100`, as a number with at most 2 decimals.

### 9.2 Transaction effects

| Case | `type` | `total` | `cash` | `credit` |
|---|---|---|---|---|
| Cash bill | `bill` | bill total | bill total | 0 |
| Credit bill | `bill` | bill total | 0 | bill total |
| Flat credit entry | `credit` | amount | 0 | amount |
| Payment received | `payment` | 0 | amount | 0 |

### 9.3 Balance

```
balance(customer) = SUM(credit_paise) over non-voided transactions
                  - SUM(cash_paise) over non-voided transactions where type = 'payment'
```

A positive balance means the customer owes the shop. A payment larger than the balance is allowed; the balance becomes negative (advance) and the spoken text says "advance".

### 9.4 Daily summary (`ledger.py`)

"Today" is the current date in `SHOP_TIMEZONE`. Convert the day's start and end to UTC to filter `created_at`. Ignore voided transactions.

```json
{
  "date": "2026-11-28",
  "total_sales": 8400,
  "cash_sales": 7200,
  "credit_given": 1200,
  "payments_received": 600,
  "bill_count": 23,
  "top_items": [
    {"item": "Chawal", "qty": 14, "unit": "kg", "revenue": 840}
  ],
  "speak_text": "Aaj ki bikri 8400 rupaye. Udhaar 1200, jama 600. Sabse zyada bika: Chawal."
}
```

- `total_sales` = sum of `total` for `bill` and `credit` transactions.
- `cash_sales` = sum of `cash` for `bill` transactions.
- `credit_given` = sum of `credit`.
- `payments_received` = sum of `cash` for `payment` transactions.
- `top_items` = top 3 by revenue, aggregated from `items_json` of `bill` transactions.

## 10. Corrections

A correction applies to the **pending entry** if one exists. Otherwise it applies to the **most recent non-voided transaction**, by creating a new pending entry with `replaces_transaction_id`. On confirm, the new transaction is inserted and the old one is marked `voided = true`.

The correction's `ParsedIntent` (`correct_last`) carries only the fields that change:

| What the user says | Parsed as | Effect |
|---|---|---|
| "nahi, 3 kilo" | one item with `name: null`, `qty: 3`, `unit: kg` | Sets that quantity on the only line. If the bill has several lines, it applies to the last line |
| "nahi, 3 kilo chawal" | item `chawal`, `qty: 3` | Sets the quantity of that line |
| "nahi, cash" / "nahi, udhaar" | `payment_type` | Switches cash or credit. Credit needs a customer, otherwise ask `customer_missing` |
| "nahi, Ramesh Kumar ko" | `customer` | Replaces the customer |
| "nahi, 500 kar do" | `amount: 500` | Changes the amount of an `add_credit` or `record_payment` entry |
| "nahi, doodh bhi" | item `doodh`, no qty | Adds a line with quantity 1 |

After applying the override, run steps 3 to 6 of the pipeline again. The same `pending_id` is kept and the preview is replaced.

## 11. Data model

All timestamps are stored in UTC.

**`catalog_items`**

| Column | Type | Notes |
|---|---|---|
| `id` | integer, primary key | |
| `name` | text, unique | Display name, for example "Chawal" |
| `aliases` | text (JSON list) | Roman and Devanagari spellings |
| `unit` | text | `kg`, `g`, `l`, `ml`, `packet`, `piece`, `dozen` |
| `price_paise` | integer | Price per catalog unit |
| `added_by_voice` | boolean | True when created by an `item_price` clarification |

**`customers`**

| Column | Type | Notes |
|---|---|---|
| `id` | integer, primary key | |
| `name` | text | Full name |
| `aliases` | text (JSON list) | Roman and Devanagari spellings |
| `phone` | text, nullable | |

**`transactions`**

| Column | Type | Notes |
|---|---|---|
| `id` | integer, primary key | |
| `customer_id` | integer, nullable | Foreign key to `customers` |
| `type` | text | `bill`, `credit`, `payment` |
| `items_json` | text | JSON list of lines (empty for `credit` and `payment`) |
| `total_paise` | integer | |
| `cash_paise` | integer | |
| `credit_paise` | integer | |
| `note` | text, nullable | |
| `voided` | boolean | Default false |
| `replaces_id` | integer, nullable | Transaction this one replaced |
| `created_at` | datetime | UTC |

**`pending_actions`**

| Column | Type | Notes |
|---|---|---|
| `id` | text, primary key | For example `p_8f2a` |
| `status` | text | `awaiting_confirmation`, `awaiting_clarification`, `confirmed`, `cancelled`, `superseded`, `expired` |
| `draft_json` | text | Resolved draft: intent, customer, lines, payment type, amount, `replaces_transaction_id` |
| `clarification_json` | text, nullable | `{type, question, options}` |
| `transaction_id` | integer, nullable | Set when confirmed (this makes confirm idempotent) |
| `created_at`, `expires_at` | datetime | Expiry is `PENDING_TTL_MINUTES` after the last update |

## 12. API

Base path `/api`. All bodies are JSON.

### POST /api/parse

Request:

```json
{
  "transcript": "Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar",
  "pending_id": null,
  "reply_lang": "hinglish"
}
```

`pending_id` is optional. `reply_lang` is `"hinglish"` (default) or `"en"`.

Possible responses:

**Preview ready (`status: "ok"`)**

```json
{
  "status": "ok",
  "intent": "create_bill",
  "pending_id": "p_8f2a",
  "preview": {
    "type": "bill",
    "customer": {"id": 1, "name": "Ramesh Sharma", "is_new": false},
    "lines": [
      {"item_id": 1, "item": "Chawal", "qty": 2, "unit": "kg", "unit_price": 60, "line_total": 120},
      {"item_id": 5, "item": "Tel", "qty": 1, "unit": "l", "unit_price": 150, "line_total": 150}
    ],
    "total": 270,
    "payment_type": "credit",
    "warnings": [],
    "replaces_transaction_id": null
  },
  "speak_text": "Ramesh Sharma ko 2 kilo Chawal, 1 litre Tel. Total 270 rupaye, udhaar. Sahi hai?",
  "parser_used": "rule"
}
```

For `add_credit` the preview has `type: "credit"`, empty `lines` and `total` equal to the amount. For `record_payment` it has `type: "payment"`, empty `lines` and `total` equal to the amount.

**Clarification (`status: "needs_clarification"`)**: see section 8.4.

**Confirmed (`status: "confirmed"`)**

```json
{
  "status": "confirmed",
  "transaction": {"id": 17, "type": "bill", "total": 270, "customer_id": 1, "created_at": "2026-11-28T09:42:10Z"},
  "balance_after": 1240,
  "speak_text": "Theek hai, save ho gaya. Ramesh Sharma ka baaki ab 1240 rupaye hai."
}
```

`balance_after` is `null` when there is no customer.

**Cancelled (`status: "cancelled"`)**: `{"status":"cancelled","speak_text":"Theek hai, cancel kar diya."}`

**Answer (`status: "answer"`)**

```json
{
  "status": "answer",
  "intent": "query_balance",
  "answer": {"customer": {"id": 3, "name": "Sunita Devi"}, "balance": 340},
  "speak_text": "Sunita Devi ka 340 rupaye baaki hai."
}
```

For `daily_summary`, `answer` is the summary object from section 9.4.

**Error (`status: "error"`)**

```json
{
  "status": "error",
  "code": "unknown_intent",
  "message": "Could not understand the command.",
  "speak_text": "Samajh nahi aaya, dobara boliye."
}
```

Error codes: `unknown_intent`, `customer_not_found`, `unclear_answer`, `invalid_input`.

### POST /api/confirm and POST /api/cancel

Request: `{"pending_id": "p_8f2a"}`. Same response shapes as above. Confirming an already confirmed pending returns the same `confirmed` response with the same transaction (R4).

HTTP codes: `404` unknown id, `410` expired, `409` the pending entry is awaiting clarification and cannot be confirmed yet. Error body: `{"status":"error","code":"...","message":"...","speak_text":"..."}`.

### GET /api/catalog and POST /api/catalog

GET returns `[{"id":1,"name":"Chawal","unit":"kg","price":60,"aliases":["rice","chaval","चावल"]}]`.

POST body: `{"name":"Kurkure","unit":"packet","price":20,"aliases":["kurkure"]}`. Returns `201` with the item. Duplicate name returns `409`.

### GET /api/customers and POST /api/customers

GET returns `[{"id":1,"name":"Ramesh Sharma","phone":"9876500001","balance":1240}]`.

POST body: `{"name":"Suresh","phone":"9876500009","aliases":["सुरेश"]}`. Returns `201` with the customer.

### GET /api/ledger/{customer_id}

```json
{
  "customer": {"id": 1, "name": "Ramesh Sharma"},
  "balance": 1240,
  "entries": [
    {
      "id": 17,
      "date": "2026-11-28T09:42:10Z",
      "type": "bill",
      "description": "2 kg Chawal, 1 l Tel",
      "credit_added": 270,
      "payment_received": 0,
      "running_balance": 1240
    }
  ]
}
```

Entries are ordered oldest to newest, voided transactions are excluded, and `running_balance` is cumulative. Unknown customer returns `404`.

### GET /api/summary/today

Returns the summary object from section 9.4.

### GET /api/transactions?limit=20

Returns the latest transactions (newest first), including `customer_name`, `type`, `total`, `cash`, `credit`, `voided` and `created_at`. Default `limit` is 20, maximum 100.

### GET /health

Returns `{"status":"ok","llm_enabled":false}`. `llm_enabled` is true when a usable API key is set.

## 13. Spoken text (`speak.py`)

All `speak_text` values come from templates. Quantities drop trailing zeros (`2.0` becomes `2`). Units are spoken as words: `kg` as "kilo", `l` as "litre", `g` as "gram", `ml` as "ml".

| Situation | Hinglish (default) | English (`reply_lang: "en"`) |
|---|---|---|
| Bill preview | "{customer} ko {lines}. Total {total} rupaye, {udhaar/cash}. Sahi hai?" | "{lines} for {customer}. Total {total} rupees, {credit/cash}. Is that right?" |
| Bill preview, no customer | "{lines}. Total {total} rupaye, cash. Sahi hai?" | "{lines}. Total {total} rupees, cash. Is that right?" |
| Flat credit | "{customer} ke khate mein {amount} rupaye udhaar. Sahi hai?" | "{amount} rupees credit on {customer}'s account. Is that right?" |
| Payment | "{customer} se {amount} rupaye mile. Sahi hai?" | "Received {amount} rupees from {customer}. Is that right?" |
| New customer | add "Naya customer." before the preview sentence | add "New customer." before the preview sentence |
| Confirmed | "Theek hai, save ho gaya." plus the balance sentence when a customer exists | "Done, saved." plus the balance sentence |
| Balance sentence | "{customer} ka baaki ab {balance} rupaye hai." | "{customer} now owes {balance} rupees." |
| Balance zero | "{customer} ka kuch baaki nahi hai." | "{customer} owes nothing." |
| Advance | "{customer} ne {x} rupaye advance diye hain." | "{customer} has {x} rupees in advance." |
| Cancelled | "Theek hai, cancel kar diya." | "Okay, cancelled." |
| Item price question | "{item} ka rate kya hai?" | "What is the price of {item}?" |
| Customer missing | "Kiske khate mein likhna hai?" | "Whose account should I write this on?" |
| Customer choice | "{a} ya {b}?" | "{a} or {b}?" |
| Summary | "Aaj ki bikri {total_sales} rupaye. Udhaar {credit_given}, jama {payments_received}. Sabse zyada bika: {top_item}." | "Today's sales are {total_sales} rupees. Credit {credit_given}, payments {payments_received}. Top item: {top_item}." |
| Not understood | "Samajh nahi aaya, dobara boliye." | "Sorry, I did not understand. Please say it again." |
| Pending expired | "Woh entry purani ho gayi, dobara boliye." | "That entry has expired. Please say it again." |

## 14. Error handling

- Wrap each request in a handler that returns the JSON error format and logs the exception. Never return a stack trace.
- A parser failure falls back to the rule parser. If the rule parser also finds no intent, return `unknown_intent`.
- Pydantic validation errors on request bodies return HTTP `422` (FastAPI default) and need no custom text.
- A database error during confirm rolls back and returns HTTP `500` with the JSON error format. The pending entry stays `awaiting_confirmation` so the user can retry.

## 15. Seed data

Seed only when the tables are empty and `SEED_ON_START` is true. Prices are for demo.

**Catalog (20 items)**

| # | Name | Unit | Price (₹) | Aliases (Roman and Devanagari) |
|---|---|---|---|---|
| 1 | Chawal | kg | 60 | rice, chaval, चावल |
| 2 | Atta | kg | 45 | aata, flour, आटा |
| 3 | Cheeni | kg | 44 | chini, sugar, चीनी |
| 4 | Namak | kg | 20 | salt, नमक |
| 5 | Tel | l | 150 | oil, sarson tel, तेल |
| 6 | Dal | kg | 130 | daal, toor dal, arhar, दाल |
| 7 | Chai Patti | packet | 110 | chaipatti, tea, चाय पत्ती |
| 8 | Doodh | l | 56 | milk, दूध |
| 9 | Parle-G | packet | 10 | parle g, parleg, biscuit, पारले जी |
| 10 | Maggi | packet | 14 | noodles, मैगी |
| 11 | Sabun | piece | 35 | soap, साबुन |
| 12 | Haldi | kg | 220 | turmeric, हल्दी |
| 13 | Jeera | kg | 480 | zeera, cumin, जीरा |
| 14 | Mirch | kg | 320 | lal mirch, chilli, मिर्च |
| 15 | Aloo | kg | 30 | potato, आलू |
| 16 | Pyaaz | kg | 35 | onion, प्याज |
| 17 | Tamatar | kg | 40 | tomato, टमाटर |
| 18 | Anda | piece | 7 | egg, ande, अंडा |
| 19 | Bread | packet | 40 | double roti, ब्रेड |
| 20 | Surf | packet | 20 | detergent, washing powder, सर्फ |

**Customers (5)**

| # | Name | Aliases | Phone |
|---|---|---|---|
| 1 | Ramesh Sharma | ramesh sharma, रमेश शर्मा | 9876500001 |
| 2 | Ramesh Kumar | ramesh kumar, रमेश कुमार | 9876500002 |
| 3 | Sunita Devi | sunita, सुनीता | 9876500003 |
| 4 | Mohammed Imran | imran, इमरान | 9876500004 |
| 5 | Lakshmi Amma | lakshmi, लक्ष्मी | 9876500005 |

Do not seed any transactions. Tests create their own.

## 16. Acceptance examples

With the seed data and **no API key**, each row must give the stated result.

| # | Input transcript | Expected |
|---|---|---|
| 1 | `Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar` | `ok`, create_bill, credit, lines 120 + 150, total 270 |
| 2 | `2 kilo chawal aur ek Parle-G` | `ok`, cash bill, no customer, total 130 |
| 3 | `Ramesh ko 1 kilo atta udhaar` | `needs_clarification`, options Ramesh Sharma and Ramesh Kumar |
| 4 | `dedh kilo cheeni` | qty 1.5, total 66 |
| 5 | `100 gram haldi` | qty 0.1 kg, total 22 |
| 6 | `dhai sau gram jeera` | qty 0.25 kg, total 120 |
| 7 | `Maggi 3 packet` | total 42 |
| 8 | `Sunita ke khate mein 340 likh do` | add_credit, total 340 |
| 9 | `Sunita ne 200 diye` | record_payment, total 200 |
| 10 | `Sunita ka kitna baaki hai` | `answer`, balance from the ledger (340 after row 8 confirmed, 140 after row 9 confirmed) |
| 11 | `आज का हिसाब` | `answer`, daily summary |
| 12 | `रमेश शर्मा को 2 किलो चावल उधार` | create_bill, Ramesh Sharma, credit, total 120 |
| 13 | `Suresh ko 1 kilo atta udhaar` (Suresh not in database) | `ok`, `customer.is_new: true`, total 45 |
| 14 | `Suresh ka kitna baaki` | `error`, code `customer_not_found` |
| 15 | `kurkure 2 packet`, then answer `20 rupaye` | clarification `item_price`, then preview with line total 40 and the catalog row created |
| 16 | pending bill of 2 kg chawal, then `nahi, 3 kilo` | same `pending_id`, qty 3, total 180 |
| 17 | pending bill, then `haan` | `confirmed`, transaction saved |
| 18 | pending bill, then `nahi` | `cancelled`, nothing saved |
| 19 | confirm the same `pending_id` twice | one transaction only, second call returns the same transaction |
| 20 | `Ramesh ko 1 kilo atta udhaar`, answer `pehla` | Ramesh Sharma chosen |
| 21 | `blah blah` | `error`, code `unknown_intent` |
| 22 | pending older than `PENDING_TTL_MINUTES` | treated as expired, response has `note: "pending_expired"` |

## 17. Tests required

All tests run without network access and with `ANTHROPIC_API_KEY` unset.

- `test_numbers.py`: digits, decimals, `dedh`, `dhai sau`, `paanch sau`, `teen sau pachas`, `sava do` (2.25), `paune do` (1.75), `saade teen` (3.5), Devanagari words.
- `test_units.py`: alias normalization and conversions (`g` to `kg`, `ml` to `l`, `dozen` to `piece`, mismatch warning).
- `test_matcher.py`: alias match, Devanagari match, spelling variants (`zeera`), ambiguity (Ramesh), no-match.
- `test_billing.py`: rounding (0.1 kg × ₹220 = 22), 1.5 × 44 = 66, multi-line totals, balance formula, voided transactions excluded.
- `test_rule_parser.py`: every row of section 16 that is a parsing case, in both Roman and Devanagari.
- `test_flow_api.py`: end-to-end with `TestClient` and a temporary SQLite database: parse, confirm, ledger, balance query, daily summary, correction (pending and saved), clarification (customer and price), cancel, idempotent confirm, expired pending, LLM fallback (mock the LLM parser to raise and check that `parser_used` is `"rule"`).
