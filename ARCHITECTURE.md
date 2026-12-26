# Architecture

One Python app (FastAPI, `app/`) does everything: it reads failed deliveries (NDRs) from the transport system (TMS), chats with customers, writes the result back, and shows the desk a console. It runs as one process with one database. The pages are plain JavaScript with no build step.

```mermaid
flowchart LR
  TMS[(TMS)] -- "webhook + polling" --> W[Worker]
  W -- "first message, reminder, call" --> A[Agent]
  C["Customer chat and voice call"] <--> A
  T["Test hooks"] <--> A
  A --> S["Service: chats, opt-outs, write ledger"]
  O[Ops console] --> S
  S --> DB[(Database)]
  S -- "one key per write" --> K["TMS client: rate limit, retries"] --> TMS
  A -. "masked text, only if the rules cannot read it" .-> M["Model (optional)"]
```

## The parts

| Part | File | What it does |
|---|---|---|
| Web app | `app/main.py` | All routes: customer chat, console, test hooks, webhook, health |
| Worker | `app/worker.py` | Polls the TMS every 5 minutes. Every 5 seconds it looks for waiting writes to retry, interrupted plans to finish, and reminders and calls that are due |
| Agent | `app/agent.py` | Decides the next step in a chat: ask, read the plan back, write, or hand over to a person |
| Reading | `app/nlu.py`, `app/concepts.py` | Rules that turn a message into meaning: day, slot, address, language, STOP |
| Model | `app/llm.py`, `app/masking.py` | Labels masked text that the rules cannot read. Optional |
| Replies | `app/texts.py` | Every sentence the agent can say, in four languages |
| Service | `app/service.py` | Chats, opt-outs, the timeline and the write ledger |
| TMS client | `app/tms.py` | Rate limit, retries, pagination, idempotency keys, read and write health |
| Priority | `app/priority.py` | A score with reasons that decides who is contacted first |
| Private test chats | `app/practice.py` | A separate database and stand-in TMS, in memory, for each visitor |
| Pages | `app/static/` | The console and the customer chat |

## One customer message, start to finish

The customer types "kal shaam ko" (tomorrow evening).

1. `POST /api/chat/{token}` calls `Agent.receive`. It locks this chat, so two messages cannot be handled at the same time, and stores the message.
2. The rules read it: tomorrow, evening, Hinglish. STOP is checked before anything else.
3. If the rules cannot read a message, the text is masked and the model picks one label from a fixed list. If that fails too, the customer gets a numbered menu, and after three tries without progress the chat goes to a person. While an address is being collected, nothing goes to the model.
4. The agent fills in the plan and asks for whatever is missing. A new pincode is checked with the TMS.
5. It reads the whole plan back with the full date and asks for a yes.
6. On a clear yes, it stores the plan and then sends each write to the TMS.
7. The customer hears "booked" only when the TMS has confirmed. If there is no clear answer within 40 seconds, not counting waits for the rate limit, they hear that it is still being saved. The worker carries on and tells them when it is done.

The voice call uses the same path. The browser turns speech into text and reads the replies aloud.

If the customer never answers: one reminder after 45 minutes, one call 45 minutes later, then the desk. None of this happens between 9 pm and 8 am.

## How a write stays safe

The TMS sometimes saves a change and then loses its reply, and a plain retry could then book twice. Five things prevent that:

1. **Saved first.** The write goes into the `writes` table as `pending` before it is sent, so a crash cannot forget it.
2. **One key.** The Idempotency-Key is a hash of the failed delivery, the action and the details. Every retry sends the same key, so the TMS can spot a repeat.
3. **One live write.** A unique database index allows one pending or done write per shipment and action. A second re-attempt cannot be stored.
4. **Look before believing an error.** If the TMS says no after an unclear try, the client reads the shipment. If our change is already there, the write counts as done.
5. **The whole plan is stored.** If the app stops between an address change and a booking, the worker finishes the rest after a restart.

A clear refusal is not retried. It goes to the desk with the reason, except a refused pincode, which the customer is asked for again.

| Status of a write | Meaning | What the customer hears |
|---|---|---|
| `pending` | Stored, no clear answer yet | Still being saved |
| `done` | The TMS confirmed it | Booked, updated or switched |
| `rejected` | The TMS said no | A person will help, or please send another pincode |

## Data model

| Table | Holds | Rule that matters |
|---|---|---|
| `tenants` | One row per TMS key | Data of different keys stays apart |
| `shipments` | The parcel and why it failed | One row per NDR |
| `conversations` | Language, status, outcome, and the plan so far as JSON | One chat per NDR |
| `messages` | Every message, from customer, agent or desk | |
| `events` | The timeline of each shipment | Only added to |
| `writes` | The write ledger | One live write per shipment and action, unique key |
| `optouts` | Who said STOP, as a hash of the phone | Checked before every message is sent |

SQLite is the default. Setting `DATABASE_URL` switches to Postgres, and the tests run on both.

## Test hooks

Switched on with `EVAL_HOOKS_ENABLED=true`. They use the same agent and write code as real customers.

- `POST /api/eval/conversations` with `{"awb", "tms_api_key"}` reads the NDR with that key and returns the first message.
- `POST /api/eval/conversations/{id}/messages` with `{"text"}` returns the replies after the write has finished, or "still being saved" if the TMS gives no clear answer in time.

## Main choices and trade-offs

| Choice | Why | What it costs |
|---|---|---|
| Fixed replies, not generated ones | A sentence that does not exist cannot promise a refund | Less natural than a free chat |
| Rules first, model second | Free, fast and testable, and it works with no model | New wording needs new rules |
| The model only labels | A wrong label still needs the customer's yes | It cannot solve unusual requests |
| Polling as well as the webhook | The TMS team said the webhook drops events | A missed event waits for the next poll |
| A change to a booked slot goes to the desk | The TMS docs do not say if a second booking replaces the first | More work for the desk |
| One process | The rate limit and the locks are simple and live in memory | It cannot run as several copies yet |

## Known limits

- **Storage:** the free host has no lasting disk, so chats, opt-outs and waiting writes in the demo are cleared on a restart. A real rollout needs Postgres. This is the first thing to change.
- **Scale:** the TMS allows 30 calls a minute per key. Several copies of the app would need a shared rate limit and shared locks.
- **Channel:** it is a web chat and an in-browser call, not WhatsApp or a phone line.
- **Access:** the public demo has no sign-in. A rollout needs a login per person and roles.
- **Results:** "rescued" means the TMS accepted the fix. The sandbox does not say if the parcel was then delivered.
- **Language:** new wording can still be misread. The read-back and the menu catch most of it, not all.

More detail: [README](README.md) for results and how to run it, and the [discovery note](docs/discovery.md) for scope and risks.
