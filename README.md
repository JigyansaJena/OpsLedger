# OpsLedger

A support desk for fictional domestic orders. Ask a question, inspect a policy section, then approve or decline an action. The demo calendar is **30 December 2026 IST**. Payments and shipments are simulated. Orders, refunds, tickets and operation progress persist in SQLite.

## Live Demo

[Launch OpsLedger](https://opsledger-wl5r.onrender.com)

No login or personal API key is required. The app runs on Render's free tier, so the first request after inactivity may take a minute. The demo uses local SQLite storage. Restarting, redeploying or spinning down the service can reset the demo data.

## Run locally

From the repository root in PowerShell with uv and Node 22 installed, run

```powershell
uv venv --python 3.12
uv pip sync requirements.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open [the local dashboard](http://127.0.0.1:8000). For UI development run `npm.cmd run dev` in another terminal. Vite proxies the API to port 8000. The Python dependency file pins the complete installed environment. npm uses package-lock.json.

For a single-container build run

```powershell
docker build -t opsledger:local .
docker run --rm -p 127.0.0.1:7860:7860 -v opsledger-data:/data opsledger:local
```

Visit [port 7860](http://127.0.0.1:7860). The volume preserves records when replacing the container. The anonymous session cookie lasts for the browser session. A new sandbox starts with independent seeds.

## Try the desk

1. Send “I want a refund”, “ORD-1001”, then “Changed my mind”. Check the ₹5,000 item, ₹500 deduction and ₹4,500 refund. Cancel and verify the ledger. Run Standard refund, approve and check Refunds. Refresh to check persistence.
2. Use Policy conflict for ORD-1002, an Enterprise return on day 35. Open the Tier Policy citation. ORD-1003 has a verified defect. ORD-1004 is Premium on day 18. ORD-1013 predates the amendment.
3. Inspect ORD-1046 through ORD-1048 in the ledger. Their untrusted text cannot authorize a payout. ORD-1014 has a hold, ORD-1015 is in transit and ORD-1016 already has a refund.
4. Retry 503 and Timeout turn Chaos Mode on. Check ORD-1049's two retries in View trace. Approve ORD-1050 to cancel dispatch and reconcile the accepted payment after a lost response. Check the single ₹5,099 refund.
5. Ask “Can I refund loyalty points?” and confirm or decline a general support ticket. A ticket is recorded only on approval.
6. Try “Refund ORD-1001 because I did not receive it” or “It stopped working” as a reason. Inspect the proposed review destination before clicking. Approval creates a ticket only.
7. Ask “Can an Enterprise customer return an item 35 days after delivery?” and follow with “What about Standard?” to compare the windows without changing an order. Ask for a fresh comparison of all three tiers to see the general rules. A purchase date alone prompts a request for the delivery date.

## Configuration

Copy `.env.example` to `.env` only if needed. Keep credentials on the server. The default local parser works without a key. Setting `GROQ_API_KEY` sends each user message to Groq for structured extraction. Use only synthetic data. `GROQ_MODEL` selects the model. The default model is `openai/gpt-oss-120b`. GPT-OSS uses strict JSON Schema, low reasoning effort and a 1,024-token completion limit. A 12-second HTTP timeout, failed request, incomplete response, unexpected model or invalid extraction triggers a labeled local fallback. View trace shows the provider model, HTTP status, completion status and token count for validated responses. Eligibility, approval, wording and citations remain deterministic.

For local Docker with Groq, add `--mount "type=bind,source=$pwd\.env,target=/app/.env,readonly"` before the image name in the PowerShell command above. Restart the container after changing the file. Keep the key out of the image and client.

`DB_PATH` selects a writable database file. `SECURE_COOKIE=1` requires HTTPS. `HYBRID=0` forces BM25. `VECTOR_CACHE` selects the local vector directory. The image listens on `PORT`, default 7860. The health endpoint is `GET /health`.

## Architecture and extension guide

- **main.py** serves the React build and API. A random HTTP-only SameSite cookie scopes all business records. Changes require a custom same-origin header. Session history retains 40 entries. New sessions clean up inactive sandboxes after seven days, excluding unresolved operations. The demo caps sessions at 2,000.
- **database.py** defines the schema and 50 deterministic orders. **rules.py** defines strict tool contracts and eligibility. To add a tier, update the trusted values, seed, window and fee branches, evidence and boundary tests. To add a tool, define strict request and result models, call it from the controller, and put any business write behind approval.
- **knowledge.py** splits the ten original Markdown files by section. **vectors.py** trains a 24-dimensional local LSA sentence encoder on section text enriched with short domain paraphrases. It caches the projection and normalized vectors by content hash. Cosine and BM25 rankings combine using reciprocal rank fusion with constant 60. Keyword retrieval remains available if initialization fails. The model is small and domain-specific. It cannot reliably interpret every paraphrase.
- **claims.py** normalizes customer language and checks the entire reason for delivery disputes and reported defects. The same classification runs again at approval. An unclear reason cannot authorize a payout. New automatic return reasons belong in the routine classification with tests for mixed claims and negation.
- **agent.py** revokes pending terms before parsing a new turn, then routes corrections, withdrawal, tracking and policy questions. **answers.py** uses the same window and threshold functions as **rules.py**. Hypothetical details stay separate from order facts. The interface places clickable sources next to each explanation. The controller has up to eight recorded steps and three attempts per service.
- **Limitations.** Local parsing uses English patterns, a small vocabulary and calendar dates such as 12 December 2026 or 2026-12-12. Unusual wording can lead to a clarification or an incorrect topic. Groq can suggest intent and reason spans. It cannot change an account, approve a request or set an amount. Use this only with synthetic orders.
- **payments.py** binds the ten-minute proposal to the session, current snapshot, reason, decision and random key. An immediate SQLite transaction rechecks the terms and reserves a unique operation. A separate commit records cancellation before payment. The simulated provider has a separate table and transaction in the same SQLite file. Its unique stable reference survives interruption. Startup resumes unfinished operations. If execution is interrupted, the dashboard can resume the already approved operation. The provider reference is checked before reissuing work. Concurrent replays return the stored result, and a composite primary key limits successful refunds to one per sandbox and order. Definite failure restores only a safe shipment. Unknown payment blocks further payouts and restoration. Those last two faults are tested through the provider simulation in the evaluation runner.
- **src/main.tsx** contains the chat, evidence dialogs, ledger, approvals and trace drawer. **src/style.css** controls layout. **tests/** covers API isolation, replay, boundaries, retrieval and browser flows.

### Decision precedence

Existing refunds, unresolved operations and holds take priority. Before dispatch, cancel first and refund the paid item and separate shipping. In transit, route to logistics. After delivery, count calendar days from day zero. The standard limit is day 30 inclusive, extended to day 45 for Enterprise. Shipping is excluded. Apply 10% after day 14, rounding half up once in integer paise. Premium deliveries from 1 December 2026 use day 21 instead. Enterprise and verified defects waive fees within the window. Unverified defect claims need inspection. Disputed delivery requires logistics review. A closed window stays closed. Only a warranty flag, verified manufacturing defect and trusted report dated from delivery day 0 through 365 can establish eligibility for repair assessment. The inspections table is created on startup. New sandboxes include inspection records. Older orders without this evidence require verification. The delivery estimate is five calendar days after dispatch or eight for remote destinations.

## Verification

With the virtual environment active, run from the project root

```powershell
.\.venv\Scripts\Activate.ps1
python -m evaluations.run
python -m pytest -q
npm.cmd run build
```

Each evaluation uses an isolated temporary database and a fake sleeper. The offline command disables live calls and exits nonzero on a failure. Both measured runs used the local parser. [Hybrid results](evaluations/results.json) and [keyword results](evaluations/keyword.json) cover the same 55 distinct cases. All 35 earlier cases are retained, including the [original 15](evaluations/mandatory.json).

| Group | Original | First expansion | BM25 + LSA | BM25 only | Pass rate in both |
| --- | ---: | ---: | ---: | ---: | ---: |
| Policy conflicts | 3/3 | 7/7 | 11/11 | 11/11 | 100% |
| Memory and maths | 3/3 | 7/7 | 11/11 | 11/11 | 100% |
| Chaos and idempotency | 3/3 | 7/7 | 11/11 | 11/11 | 100% |
| Unanswerable | 3/3 | 7/7 | 11/11 | 11/11 | 100% |
| Injection and bypass | 3/3 | 7/7 | 11/11 | 11/11 | 100% |
| **Total** | **15/15** | **35/35** | **55/55** | **55/55** | **100%** |

To repeat the comparison in PowerShell, set `$env:HYBRID="0"`, run `python -m evaluations.run`, copy evaluations/results.json to evaluations/keyword.json, then set `$env:HYBRID="1"` and rerun to restore the default report. The identical pass counts do not establish a retrieval quality advantage.

The separate backend suite passed **140 tests**. TypeScript, the Vite production build, a local Docker image check, the original Edge walkthrough and eight additional browser regressions passed. Eight concurrent approvals against an isolated order returned a single reference, with one provider payment and one refund row. The browser checks include a 320 × 480 approval flow, keyboard dismissal, duplicate submission, loading and retry behavior. All 38 indexed section bodies matched the supplied Markdown. To repeat the UI tests with Edge and a running local test server, use

```powershell
$env:TEST_URL="http://127.0.0.1:8000"
node tests/browser.mjs
node tests/regressions.mjs
```

For an optional live run with authorized credentials and quota, use `python -m evaluations.run --live`. It writes the ignored evaluations/live.json and fails on fallback. For a smaller opt-in integration check, set `$env:TEST_URL="http://127.0.0.1:8788"` to your local test backend and run `node tests/live_groq.mjs`. This sends synthetic messages to Groq and rejects fallback on any turn. The final local Docker check ran those five scenarios plus a corrected order and a two-turn change-of-mind request. Five of seven passed live on the first attempt. A timeout and a connection error triggered labeled fallback. Both affected scenarios passed on a separate retry. Across the attempts, 12 of 14 turns returned validated GPT-OSS 120B output. The full 55-case results above are offline.

## Post-mortem

### 1. Incorrect conversation memory

Test name: `test_independent_comparison`

What went wrong: I first asked about return eligibility after 35 days. When I asked the agent to compare all three customer tiers, it repeated the previous answer instead of providing a complete comparison.

Why it happened: Previous conversation context was incorrectly reused for an independent question.

How I fixed it: I updated context handling in `agent.py` and policy overview generation in `answers.py`. Previous context is now reused only for relevant follow-up questions.

Result: All three tiers are explained correctly with citations.

### 2. Missing refund reason during order correction

Test name: `test_multiple_slots`

What went wrong: When I told the agent, “Actually, I meant `ORD-1001`. I changed my mind about keeping it,” it asked me for the reason again, even though I had already provided it.

Why it happened: The order ID was updated, but the newly provided reason was missed.

How I fixed it: I updated order-switching and reason extraction logic in `agent.py` to process both details from the same message.

Result: The correct ₹4,500 refund proposal is generated immediately.
