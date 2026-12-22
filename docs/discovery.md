# Discovery note: Dellivery NDR rescue pilot

Sources: client brief (Ritu Malhotra), kick-off call (Ritu, Karan, Fatima), 2,000 sandbox NDR events, 300 labelled conversations. Items marked **[assumption]** were not said by the client and need a yes from them.

## Who is involved

| Who | What they need |
|---|---|
| Customer with a failed delivery | Fix it in one short chat, in their own language, without a call |
| NDR desk (Fatima, 40 people, Gurugram) | See every chat, take over any of them, get only the hard ones |
| Ops head (Ritu) | RTO rate down, a count of rescues, cost per rescue under ₹10 |
| TMS team (Karan) | No double bookings, no more than 30 calls a minute |
| Brands | No promises made in their name |
| Courier | A right address and one firm slot on the next run |

## Today's process

Delivery fails, the courier picks a reason code, the desk calls from a spreadsheet. They reach about 35% of customers, usually after the parcel is already marked for return. An RTO costs the brand ₹150 to ₹200.

What the 2,000 events show:

- 38% customer not reachable, 23% address issue, 14% asked for later, 13% refused, 12% cash not ready. **About 87% have a reason that a chat can plausibly fix.**
- 51% are already on attempt 2, so speed matters more than persuasion.
- 31% have no preferred language, so the opener cannot assume one. 13% prefer Tamil, 34% Hindi.
- All are COD.

## Success metrics

| Metric | Today | 4-week target | How it is measured |
|---|---|---|---|
| RTO rate, pilot brands | 31% | below 24% | TMS final status, pilot vs. held-back shipments |
| Re-attempt success | not known, baseline in week 1 | above 70% | Delivered ÷ re-attempts booked by the agent |
| Median time to resolve | not known | under 2 hours | First message to accepted TMS write |
| Contacted within 30 min of failure | about 35% reached at all | 95% | Failure time to first message |
| Cost per rescued shipment | not tracked | under ₹10 | (Messages + model tokens) ÷ rescues |
| Double-booked re-attempts | happened last quarter | **0** | Shipments with more than one active re-attempt |
| Messages sent after STOP | not tracked | **0** | Message log against opt-out time |

**"Rescued" in the console means the TMS accepted a re-attempt, a new address or a prepaid switch.** It is a leading number. The real one is "delivered on the re-attempt", which the sandbox does not report. We should not show Ritu the first as if it were the second.

## In scope for the pilot

- All five reason codes, in English, Hinglish, Hindi and Tamil.
- Four outcomes written to the TMS: re-attempt, address, prepaid, RTO. Plus opt-out.
- Every write is read back to the customer and needs a yes first.
- One reminder, one call, then the desk. Ops console with human takeover.
- Brand settings: tone, languages, allowed actions.

## Out of scope, and why

| Left out | Why |
|---|---|
| Real WhatsApp numbers | Template approval takes longer than the placement. The channel is a web chat behind one small interface |
| Changing a slot after it is booked | The TMS docs do not say if a second re-attempt replaces the first. A wrong guess is a double booking, so these go to the desk |
| Persuading people who refuse | Ritu: "Don't fight" |
| Collecting payment | The TMS sends the link |
| Refund or damage claims | Brand policy. Goes to the desk |
| Phone calls over a telephony line | The build has one spoken call in the web chat after an unanswered reminder. A real number needs a provider that Legal approves |

## Risks

| Risk | What we do about it |
|---|---|
| A write succeeds but the reply is lost, and a retry books twice | Intent saved before the call, one fixed Idempotency-Key per write, at most one live re-attempt per NDR in our database |
| Customer data in third-party AI logs | Phones, names, addresses and long numbers are masked. Text given while we ask for an address never goes to a model |
| The model promises a discount | The model only labels messages. Every reply is a reviewed template |
| Wrong slot from "kal" or "parso" | The full date is always read back before booking |
| "Rescued" looks good while RTO does not move | Hold back 10% of shipments as a control group |
| TMS outage | Writes queue and retry. The customer is told it is still being saved, not that it is done |
| Rate limit: 30 a minute is about 10 rescues a minute | Customer writes go ahead of polling. A higher limit is needed before all 2,000 brands |

## Open questions for the client

1. Does a second re-attempt replace the first or add to it?
2. Does an address update alone put the parcel on the next run?
3. Is STOP per brand or for all of Dellivery? We treat it as all of Dellivery. **[assumption]**
4. May we send reminders at night? We hold them from 9 pm to 8 am. **[assumption]**
5. When does each slot start and end? We never quote hours to customers.
