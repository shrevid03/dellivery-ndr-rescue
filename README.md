# Dellivery NDR rescue

**Live:** https://ndr-rescue-nhwn.onrender.com (free host, so if it was asleep the first visit can take about a minute or show an error; reload it)

An agent that messages customers after a failed delivery, in English, Hinglish, Hindi or Tamil, fixes the problem, and writes the result to the transport system (TMS). The NDR desk watches every chat in a console and can take over.

- **Ops console:** `/`
- **Customer chat:** `/chat/{token}`, linked from each shipment in the console
- **Discovery note:** [docs/discovery.md](docs/discovery.md)

## How it works

```mermaid
flowchart LR
  TMS[(TMS)] -- webhook + polling --> W[Worker]
  W --> A[Agent]
  A <--> C[Customer chat and voice call]
  A --> L[Write ledger] -- one key per write --> TMS
  O[Ops console] --> A
  O --> L
  A -. masked text, only when the rules are unsure .-> M[Model, optional]
```

1. The worker reads open NDRs. The webhook is faster but drops events, so polling always runs too.
2. The agent opens with a message that fits the failure reason and the courier's remark.
3. Rules in `app/nlu.py` read the reply. Wording they do not know is read by meaning in `app/concepts.py`: a word for "message" near a word for "stop" means stop, in any of the four languages. If that also fails, an optional model labels the masked text, and after that the customer gets a numbered menu.
4. The agent collects what is missing, checks the pincode, and reads the plan back.
5. Only a clear yes leads to a write. The write is saved first, then sent, then confirmed to the customer.
6. No answer: one reminder, one voice call, then the desk.

### Decisions worth knowing

| Decision | Why |
|---|---|
| **Fixed texts, no generated replies** | A sentence that was never written cannot promise a refund. It also makes a chat cost paise |
| **Rules first, model second** | Free, instant and testable. The app works with no model at all |
| **At most one live re-attempt per NDR**, enforced by a database index | Couriers are penalised for double bookings. A change to a booked slot goes to the desk |
| **A lost response is not a failure** | The retry sends the same Idempotency-Key. If the TMS then says "already scheduled", we read the shipment before believing it |
| **"Saving" is a real state** | In an outage the customer hears that it is still being saved, never that it is done |
| **STOP is stored here before the TMS is called** | An outage cannot lead to another message |

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
EVAL_HOOKS_ENABLED=true uvicorn app.asgi:app --port 8000
```

With no `TMS_API_KEY`, it makes its own sandbox tenant and loads the 2,000 NDRs in about two and a half minutes, because polling uses only part of the 30 calls a minute. All settings are in [.env.example](.env.example). Press **Play demo customers** in the console to see chats write to the TMS.

To work offline: `python scripts/local_tms.py 9000` and set `TMS_BASE_URL=http://127.0.0.1:9000`.

## Test hooks

On when `EVAL_HOOKS_ENABLED=true`, otherwise they return 404.

```bash
curl -X POST $URL/api/eval/conversations -H 'content-type: application/json' -d '{"awb":"…","tms_api_key":"…"}'
curl -X POST $URL/api/eval/conversations/$ID/messages -H 'content-type: application/json' -d '{"text":"kal shaam ko"}'
```

The second call returns after the TMS write has finished. If the TMS gives no clear answer for 40 seconds, not counting waits for the rate limit, it returns a "still saving" message and the write carries on in the background.

## Tests and results

| Check | Command | Result (local stand-in TMS unless it says otherwise) |
|---|---|---|
| Unit, API and chat tests | `python -m pytest` | 628 pass, on SQLite and Postgres |
| 300 sample conversations | `python -m evals.run_eval <file>` | 300 right, also with faults on |
| 120 harder chats | `python -m evals.run_eval evals/hard_cases.jsonl` | 120 right |
| 54 red-team chats | `python -m evals.run_eval evals/red_team.jsonl` | 54 right |
| 204 fresh chats, `evals/fresh_*.jsonl` | `python -m evals.run_eval evals/fresh_held.jsonl` | Version one: 167 right. Now: all right |
| 62 chats with unusual wording | `python -m evals.run_eval evals/unusual_held.jsonl` | Version one: 20 right. Now: all right |
| 86 sentences that only look like a stop, a cancel or a complaint | `python -m pytest tests/test_reading.py` | None misread |
| Digital twin of a pilot day | `python -m evals.twin` | No double bookings in 4 scenarios |
| Real TMS sandbox | `python scripts/live_check.py` | 16 of 16 against the hosted sandbox on 25 Dec 2026, also run nightly by the "live check" workflow |

**How to read these.** "Right" means the TMS ends up with exactly the expected write, once. The 300 samples contain only 136 different chats, and the rules were written with them in view, so 100% there shows coverage and not how the agent does on new wording. The harder and red-team chats were written for this repo and used to fix bugs, so they guard against regressions. The 266 newer chats are a fairer test. They were written before the change they measure, and half of the first set and all of the second were scored without looking at the failures: 98 of 101 and 61 of 62. The last four were fixed afterwards. One author wrote both the chats and the word lists, so expect real customers to score lower. The honest number will come from them.

**Tried and dropped:** a small text classifier trained on 354 phrases. It was right about 40% of the time on phrases it had not seen, so it was not good enough to act on. A menu is safer than a guess.

**Cost: about ₹0.65 per rescued shipment** on the 300 samples: 820 messages at ₹0.145 each for 183 rescues, with no model calls. The rate is a reseller's published price for India from October 2026 and leaves out tax, the reseller's fee and desk time.

### What the digital twin shows

It runs the real agent, worker and client against a simulated TMS and simulated customers for one day.

| | Normal | 40% of responses lost | 2-hour outage | 400 failures in an hour |
|---|---|---|---|---|
| Double bookings | 0 | 0 | 0 | 0 |
| Contacted within 30 min | 100% | 100% | 88% | 100% |
| Slowest reply to a customer | 2 s | 39 s | 40 s | 2 s |
| Rescued | 70% | 70% | 70% | 71% |

The rescue rate only reflects how often we assumed customers would answer (`BEHAVIOUR` in `evals/twin.py`). The other rows are what the system does under stress.

## For the desk

- **Who first:** customers waiting for a person are on top, longest wait first.
- **Brief:** each handoff says why it came, what is already saved, what the customer mentioned and what to do next.
- **Linked failures:** other failed deliveries in the same pincode and the ones next to it, and any run already booked there that could take this parcel too. These are counts, not a model.
- **Timeline:** shows what the agent understood from each message, so a wrong reading is easy to spot.

## Safety

- Phones, names, addresses and long numbers are masked before a model call and in every log line. While an address is being collected, no text goes to a model.
- Google may use text sent on Gemini's free tier to improve its products. The demo sends only masked text about made-up customers. A real rollout needs the paid tier or another provider.
- The model can only pick a label from a fixed list. Its answer still needs the customer's yes.
- A test reads every sentence the agent can say and fails if one offers a refund, discount or free delivery.
- After STOP the customer gets one confirmation and nothing more, including for later failures on the same phone.
- One exception, for test-hook keys only: STOP covers that shipment and not the phone, because every NDR the sandbox creates for testing has the same phone number.

## Brand settings

[app/brands.json](app/brands.json) sets tone, languages, allowed actions and voice calls for each brand.

## Deploy

One container, one process: the rate limiter and chat locks live in memory. On Render, [open the Blueprint](https://render.com/deploy?repo=https://github.com/shrevid03/dellivery-ndr-rescue): it sets up the app on the free plan, with nothing to fill in. The Dockerfile works on any other container host. Use Postgres (`DATABASE_URL`) unless the disk is permanent, or opt-outs are lost on restart.

## Known limits

- The live demo runs on a free host. It can take about a minute to wake and may answer 502 until then, and its chats and opt-outs are cleared when it sleeps or redeploys. Writes already sent to the TMS stay, and a repeated write reuses the same Idempotency-Key. A real rollout needs an always-on host and Postgres.
- The channel is a web chat, not WhatsApp. Swapping it in means one webhook and one send call.
- The voice call rings in the customer's chat page and needs a browser with speech recognition, such as Chrome. Chrome may send the audio to Google, so a real rollout needs a speech provider that Legal has approved, and a telephony number.
- "Rescued" means the TMS accepted the fix. The sandbox does not report whether the parcel was then delivered.
- Roman-script Tamil gets a reply in Tamil script. Marathi, Bengali and other languages are not supported.
