# Dellivery NDR rescue

**Live:** https://ndr-rescue-nhwn.onrender.com (free host, so if it was asleep the first visit can take about a minute or show an error; reload it)

An agent that messages customers after a failed delivery, in English, Hinglish, Hindi or Tamil, fixes the problem, and writes the result to the transport system (TMS). The NDR desk watches every chat in a console and can take over.

**For reviewers:** [setup](#run-it) · [.env.example](.env.example) · [test logins](#test-logins) · [feature status](#feature-status) · [AI usage log](#ai-usage-log) · [architecture](ARCHITECTURE.md)

## Start here: talk to the agent yourself

**[Be the customer](https://ndr-rescue-nhwn.onrender.com/#play/try)** opens your own private chat with the real agent. There is no sign-in, and only you can see it. It runs on a stand-in TMS that you can break, so nothing you do reaches the shared chats, the numbers on the console or the TMS sandbox.

1. Pick why the delivery failed and a language: English, Hinglish, Hindi or Tamil.
2. Set **How your TMS behaves** to "Bookings fail, reading works", then start the chat.
3. Ask for a day, for example "tomorrow evening", and say yes. The agent says the booking is still being saved, never that it is booked.
4. Set the TMS back to "Works normally" and pick **Send it again now**. Only then does the customer hear "booked".

Next to the chat, the transaction inspector shows what the customer agreed to, the request, its key, each round of sending, and whether the TMS really holds the change. Then try "Saves, but its reply is lost": the TMS keeps the booking but its answer never arrives, and the retry uses the same key, so there is still one booking.

[![A private test chat: the customer said yes while bookings fail, so the agent says it is still being saved, and the inspector shows the waiting request](docs/images/private-test-chat.png)](https://ndr-rescue-nhwn.onrender.com/#play/try)

## Hear the voice call

When a customer stays silent after the reminder, the agent rings them once and has the same conversation out loud. To answer that call yourself, press **Let the agent ring me** on [Be the customer](https://ndr-rescue-nhwn.onrender.com/#play/try) or on the Judge's map.

1. A phone screen opens in a new tab and rings for one minute. Press **Answer** and allow the microphone.
2. The agent speaks first. When it shows "Listening", say "tomorrow evening".
3. It reads the plan back. Say "yes", and it books.

Use Chrome with the sound on. The voice comes from your own computer, so Tamil needs a Tamil voice installed. Unlike the private chat, this uses a live chat with a made-up customer, so the desk sees it and the booking goes to the TMS sandbox. From the inbox, the two **Skip wait** buttons do the same for any chat with no reply yet.

## Also on the live site

- **Ops console, Rescue Studio:** `/`, or `/#tour` to start with the guided tour
- **Customer chat:** `/chat/{token}`, linked from each shipment in the console
- **Architecture:** [ARCHITECTURE.md](ARCHITECTURE.md), how it is built, and how one message and one write travel through it
- **Discovery note:** [docs/discovery.md](docs/discovery.md)

## Test logins

**There are none, and none are needed.** Every page is open, so no username or password is asked for:

| To test | Open |
|---|---|
| The agent, as a customer | [https://ndr-rescue-nhwn.onrender.com/#play/try](https://ndr-rescue-nhwn.onrender.com/#play/try) |
| The ops console, as the desk | [https://ndr-rescue-nhwn.onrender.com/#inbox](https://ndr-rescue-nhwn.onrender.com/#inbox) |
| What the brief asked for, with a button to each part | [https://ndr-rescue-nhwn.onrender.com/#map](https://ndr-rescue-nhwn.onrender.com/#map) |
| The two test hooks | [Test hooks](#test-hooks). They need only a TMS sandbox key of your own |

The console is shared, so other visitors see the same chats. All customers in it are made up. To close it on your own copy, set `CONSOLE_PASSWORD`.

## Feature status

"Done" means built, tested and working on the live site. The last column says what is still missing.

| Item | Status | Where to see it | Limit |
|---|---|---|---|
| **M1** Discovery note | Done | [docs/discovery.md](docs/discovery.md), 2 pages | |
| **M2** TMS integration: retries, rate limit, pagination, safe writes | Done | `app/tms.py`, [Reliability center](https://ndr-rescue-nhwn.onrender.com/#trust) | |
| **M3** Conversation agent: four languages, a new slot, address with pincode check, landmark, prepaid, one reminder, polite close | Done | [Be the customer](https://ndr-rescue-nhwn.onrender.com/#play/try) | Wording nobody has tested can still end in a menu or with the desk |
| **M4** Write-back and a timeline per shipment | Done | [Rescue inbox](https://ndr-rescue-nhwn.onrender.com/#inbox), open any chat | On the free demo host, timelines are cleared on a restart. Changes already in the TMS stay |
| **M5** Ops console: filters, chat view, takeover, metrics | Done | [Rescue inbox](https://ndr-rescue-nhwn.onrender.com/#inbox) | No login per person |
| **M6** Safety: masking, no promises, STOP | Done | [Safety](#safety) | On the free demo host, the app's own list of STOPs is cleared on a restart |
| **G1** Eval on the 300 samples, and ₹ per rescue | Done | [Tests and results](#tests-and-results) | The rules were written with these samples in view |
| **G2** Settings per brand | Done | [app/brands.json](app/brands.json) | Changed in the file, not on a page |
| **Bonus** Outbound voice call | **Partial** | [Hear the voice call](#hear-the-voice-call) | It rings in the browser, not on a phone line |
| **Bonus** Pincode serviceability check | Done | Give a new address in any chat | |
| **Bonus** Replies in Hindi and Tamil script | Done | [Be the customer](https://ndr-rescue-nhwn.onrender.com/#play/try) | |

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
| **"Saving" is a real state** | In an outage the customer hears that it is still being saved, never that it is done. A change of plan while saving goes to the desk |
| **The whole confirmed plan is stored before the first write** | If the app stops between two writes, it finishes the rest after a restart, once each |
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
| Unit, API and chat tests | `python -m pytest` | 870 pass, on SQLite and on Postgres. Both run on every push |
| Browser tests: the tour, town pins, sources, takeover, a recorded scenario, the simulator, health, the inspector, practice chats, the voice call's ring, phone layout | `pip install -r requirements-browser.txt && playwright install chromium && python -m pytest browser_tests` | 31 pass in Chrome, also on every push |
| 300 sample conversations | `python -m evals.run_eval <file>` | 300 right, also with faults on |
| 120 harder chats | `python -m evals.run_eval evals/hard_cases.jsonl` | 120 right |
| 54 red-team chats | `python -m evals.run_eval evals/red_team.jsonl` | 54 right |
| 204 fresh chats, `evals/fresh_*.jsonl` | `python -m evals.run_eval evals/fresh_held.jsonl` | Version one: 167 right. Now: all right |
| 62 chats with unusual wording | `python -m evals.run_eval evals/unusual_held.jsonl` | Version one: 20 right. Now: all right |
| 86 sentences that only look like a stop, a cancel or a complaint | `python -m pytest tests/test_reading.py` | None misread |
| Digital twin of a pilot day | `python -m evals.twin` | No double bookings in 4 scenarios |
| Real TMS sandbox | `python scripts/live_check.py` | 16 of 16 against the hosted sandbox on 26 Dec 2026, through the live site (add its address to the command). A daily "live check" workflow runs it too, and fails when the sandbox itself is down |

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

## The console, page by page

| Page | What it is for |
|---|---|
| **Control tower** | A town with pins for contacted customers, the results, and where everyone is now. Drag and zoom the town, or pick **Fly over** to visit the chats one by one. **Daily view** drops the pictures and puts the work queue first |
| **Rescue inbox** | Every chat, filters, the desk brief, takeover, replies and TMS writes. The **transaction inspector** shows each write: the customer's yes, the request with personal details hidden, its key, every round of sending, and a check against the TMS record |
| **Agent playground** | Eight recorded chats played step by step with the reason for each step. **[Be the customer](https://ndr-rescue-nhwn.onrender.com/#play/try)** opens a private chat with the real agent, where you pick the failure reason, the language and how the TMS misbehaves |
| **Impact simulator** | What fewer returns could be worth, from assumptions you can change |
| **Reliability center** | Live state of the app, TMS reads, TMS writes and the retry queue, each on its own, and how a lost reply does not become a second booking |
| **Judge's map** | What the client asked for, and where to see each part |

**Watch the story** plays a one-minute drawn film of one parcel, from a missed delivery to the second try. `/#story` opens it directly. It is an illustration, not a recording of the app. Its music and sounds are made in the browser and play only if the viewer picks sound. Pip, the parcel, then gives a spoken or silent tour of about two minutes. The button at the top right stops all animation, and the app starts still for people whose device asks for less motion.

**Recorded examples.** When there are no live chats, for example while the TMS sandbox is down, the console shows recorded ones and says so on every page. The customers, their messages and the times are made up. The replies, steps and scores come from the real agent, run against the stand-in TMS by `scripts/record_examples.py`. Nothing done to an example reaches the TMS, and live chats take over when they arrive.

**Practice chats.** Each one gets its own in-memory database and its own stand-in TMS (`app/practice.py`). It holds no TMS key, makes no network call to the TMS, and does not count in any number on the console. The faults on offer are failed writes, a full outage, a saved write whose reply is lost, and an answer of your own. A chat ends after 40 messages, after half an hour of silence, or on a restart. A reply that the rules cannot read still goes to the model, if one is set up, so all practice chats together share a limit.

**TMS health.** Reads and writes are judged by the last real calls, so reads can show as working while writes fail. Only a change to a shipment counts as a write, so setting the app up after a restart does not make writes look healthy. Nothing tried since the app started shows as "Not tried yet", and a last success more than 30 minutes ago as "No recent calls". Neither counts as healthy. `/healthz` returns the same under `tms`.

There is no build step and no script from another site. The pictures are drawn in code, in `art.js`, `city.js`, `story.js` and `shows.js`, and the sounds in `sound.js`, under `app/static`. Only the heading font comes from Google Fonts, on the console and not on the customer chat.

## For the desk

- **Who first:** customers waiting for a person are on top, longest wait first. The desk's other chats go by rescue priority.
- **Brief:** each handoff says why it came, what is already saved, what the customer mentioned and what to do next.
- **Linked failures:** other failed deliveries in the same pincode and the ones next to it, and any run already booked there that could take this parcel too. These are counts, not a model.
- **Timeline:** shows what the agent understood from each message, so a wrong reading is easy to spot.

### Rescue priority

New failures are contacted in order of a score from 0 to 100, and the console shows the reason for every point:

| Up to | For |
|---|---|
| 30 | Failed attempts so far. The third is likely the last chance before return |
| 30 | How recent the failure is, most in the first 30 minutes |
| 20 | How fixable the reason is, from "cash not ready" (20) down to "refused" (5) |
| 15 | Cash to collect |
| 5 | A re-attempt already booked in the same pincode, so a rider is going there |

The points are our judgement, not learned from data, because the sandbox does not say which parcels were finally delivered. A pilot should replace them with measured weights. The score only sets the order. It never overrides a STOP or quiet hours. It does not use rider capacity or whether the pincode is served, because the TMS has no capacity data and checking every pincode would use up the 30 calls a minute.

### Impact simulator

This console page works out fewer returns × cost of a return from four numbers you can change. It starts at 2,000 shipments, 31% returned today, 24% hoped for and ₹175 a return, which gives 140 fewer returns and ₹24,500. A hoped-for rate above today's shows the extra returns and the loss. **These are assumptions, not results.** The figure is gross: it leaves out messages, hosting and desk time.

## Safety

- Phones, names, addresses and long numbers are masked before a model call and in every log line. While an address is being collected, no text goes to a model.
- Google may use text sent on Gemini's free tier to improve its products. The demo sends only masked text about made-up customers. A real rollout needs the paid tier or another provider.
- The model can only pick a label from a fixed list. Its answer still needs the customer's yes.
- A test reads every sentence the agent can say and fails if one offers a refund, discount or free delivery.
- After STOP the customer gets one confirmation and nothing more: not in their other open chats, not for later failures on the same phone, and not from the desk. One function sends every message, and it checks this.
- One exception, for test-hook keys only: STOP covers that shipment and not the phone, because every NDR the sandbox creates for testing has the same phone number.

## Brand settings

[app/brands.json](app/brands.json) sets tone, languages, allowed actions and voice calls for each brand.

## Deploy

One container, one process: the rate limiter and chat locks live in memory. On Render, [open the Blueprint](https://render.com/deploy?repo=https://github.com/shrevid03/dellivery-ndr-rescue): it sets up the app on the free plan, with nothing to fill in. The Dockerfile works on any other container host. Use Postgres (`DATABASE_URL`) unless the disk is permanent, or opt-outs are lost on restart.

## AI usage log

I developed Rescue Studio using an AI-assisted engineering workflow, primarily involving Claude Code and ChatGPT. I directed the feature scope, architectural trade-offs, user experience, iterative reviews, model and hosting choices, and release decisions.

**Ideas and creative direction that were mine:**

- Red teaming the agent with hostile chats, and the digital twin. The brief asked for neither.
- The look and feel of the console: animated, illustrated, and with a guide that walks judges through it.
- Asking whether deliveries could be linked in a graph, one or two hops apart. That became the linked failures the desk sees.
- Using a second AI to challenge the first one's work.
- Shipping everything that did not depend on the TMS sandbox when it went down on 26 December, instead of waiting for it.
- Asking whether judges would find the voice call. That led to the one-click "Let the agent ring me".

Claude Code generated the implementation, tests, documentation and illustrations. ChatGPT provided additional code reviews, architectural recommendations and a UI prototype. Findings from these reviews informed subsequent implementation and validation passes.

AI-generated outputs were challenged through regression tests, adversarial scenarios, browser testing, real TMS sandbox checks and hands-on testing of the live application.

**Log by date.** Every commit also names Claude as co-author.

| When | What I did | What the AI tools did |
|---|---|---|
| 22 Dec | Brought the brief and the pilot pack. Suggested the digital twin, red teaming and the voice agent. Asked about graph networks, and agreed to keep only simple links | Claude Code proposed the design and wrote the discovery note, TMS client, agent, console, tests, red-team chats and twin |
| 23 to 25 Dec | Chose free hosting over a paid plan, and Gemini as the backup model. Created its key and put it on the host. Asked for a second version | Claude Code created the repo, matched the client to the real sandbox, deployed, and wrote 266 new test chats and the reading by meaning |
| 26 Dec, midday | Had ChatGPT review the code, and passed its findings to Claude Code | ChatGPT found bugs and suggested a priority score and an impact simulator. Claude Code checked each point against the code, fixed the real bugs and built both ideas |
| 26 Dec, afternoon | Set the direction for a new console: more animation, more graphics and a guide for judges. Ran two more reviews | ChatGPT made an HTML prototype and wrote the two reviews. Claude Code built the new console, private test chats, transaction inspector and separate read and write health |
| 26 Dec, evening | Answered the voice call out loud, reported that Claude's first steps for it did not work, and asked if judges would know about it | Claude Code added the one-click call, wrote ARCHITECTURE.md and drafted the tables in this log |

**What the AI got wrong, and how it came to light**

| Mistake | Found by |
|---|---|
| STOP in one chat did not stop the customer's other open chats | The first ChatGPT review |
| A booking that was still being saved was called "already booked" | The first ChatGPT review |
| The impact simulator did not show a loss when the hoped-for rate was above today's | A later ChatGPT review |
| A Hindi message asking for delivery tomorrow morning was read as "already received" | Claude Code, testing the live app |
| 7 of the 8 buttons on the Judge's map could not be clicked on a laptop, after Claude Code had reported that the pages worked | Claude Code, in a later browser check |

**How far to trust the tests:** Claude Code wrote both the code and its tests, so passing tests are not independent proof. The results against the real TMS sandbox are the stronger evidence.

**AI inside the app:** Gemini is optional. It only picks a label for masked text that the rules cannot read. It never writes a message to a customer and never changes the TMS. See [Safety](#safety).

## Known limits

- The live demo runs on a free host. It can take about a minute to wake and may answer 502 until then, and its chats and opt-outs are cleared when it sleeps or redeploys. Writes already sent to the TMS stay, and a repeated write reuses the same Idempotency-Key. A real rollout needs an always-on host and Postgres.
- The channel is a web chat, not WhatsApp. Swapping it in means one webhook and one send call.
- The voice call rings in the customer's chat page and needs a browser with speech recognition, such as Chrome. Chrome may send the audio to Google, so a real rollout needs a speech provider that Legal has approved, and a telephony number.
- "Rescued" means the TMS accepted the fix. The sandbox does not report whether the parcel was then delivered.
- Roman-script Tamil gets a reply in Tamil script. Marathi, Bengali and other languages are not supported.

## Before a real rollout

The public demo leaves these out on purpose, so that anyone can open it:

- **Sign-in.** `CONSOLE_PASSWORD` puts one shared password on the console. A rollout needs a login per person, roles, and a log of who did what.
- **Separation between brands.** Each TMS key's data is kept apart, but the console shows everything to everyone.
- **Data protection.** The database holds phone numbers and addresses. It needs encryption, a deletion schedule and secrets kept outside it.
- **A lasting database.** The code already supports it: set `DATABASE_URL` to a Postgres. The free host has none, so the demo loses its chats, opt-outs and waiting writes on a restart. This is the first thing to change. Tests run on Postgres on every push.
- **Volume.** `AUTO_CONTACT_LIMIT=40` keeps the demo small. Set it to 0 in a pilot, and `MAX_OPEN_CHATS` limits how many chats wait at one time.
- **An independent test set.** Chats written and labelled by someone else, with results split by language.
