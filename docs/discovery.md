# Discovery note: Dellivery NDR rescue pilot

Sources: client brief (Ritu Malhotra), kick-off call (Ritu, Karan, Fatima), 2,000 sandbox NDR events, 300 labelled conversations. **[assumption]** marks what the client still has to confirm.

## Who is involved

| Who | What they need |
|---|---|
| Customer with a failed delivery | Fix it in one short chat, in their own language |
| NDR desk (Fatima, 40 people) | See every chat, take over any, get only the hard ones |
| Ops head (Ritu) | RTO rate down, a count of rescues, cost per rescue under ₹10 |
| TMS team (Karan) | No double bookings, no more than 30 calls a minute |
| Brands and couriers | No promises in the brand's name. A right address and one firm slot |

## Today's process

The courier picks a reason code and the desk calls from a spreadsheet. They reach about 35% of customers, usually after the parcel is marked for return. An RTO costs the brand ₹150 to ₹200. What the 2,000 events show:

- 38% customer not reachable, 23% address issue, 14% asked for later, 13% refused, 12% cash not ready. **About 87% have a reason that a chat can plausibly fix.**
- 51% are already on attempt 2, so speed matters more than persuasion. All are COD.
- 31% have no preferred language, so the opener cannot assume one. 13% prefer Tamil, 34% Hindi.

## Success metrics

| Metric | Today | 4-week target | How it is measured |
|---|---|---|---|
| RTO rate, pilot brands | 31% | below 24% | TMS final status, pilot vs. held back |
| Re-attempt success | baseline in week 1 | above 70% | Delivered ÷ re-attempts booked |
| Median time to resolve | not known | under 2 hours | First message to accepted TMS write |
| Contacted within 30 min | 35% reached at all | 95% | Failure time to first message |
| Cost per rescue | not tracked | under ₹10 | (Messages + model tokens) ÷ rescues |
| Double-booked re-attempts | seen last quarter | **0** | Shipments with two active re-attempts |
| Messages sent after STOP | not tracked | **0** | Message log against opt-out time |

**"Rescued" in the console means the TMS accepted a re-attempt, a new address or a prepaid switch.** The real number is "delivered on the re-attempt", which the sandbox does not report. We should not show Ritu the first as if it were the second.

## In scope for the pilot

- All five reason codes, in English, Hinglish, Hindi and Tamil.
- Four outcomes written to the TMS: re-attempt, address, prepaid, RTO. Plus opt-out.
- Every write is read back to the customer and needs a yes first. One reminder, one call, then the desk.
- Ops console with human takeover. Brand settings: tone, languages, allowed actions.

## Out of scope, and why

| Left out | Why |
|---|---|
| Real WhatsApp numbers | Template approval takes longer than the placement. We use a web chat |
| Changing a booked slot | The TMS docs do not say if a second re-attempt replaces the first, so these go to the desk |
| Persuading refusals, refund claims | Ritu: "Don't fight". Claims are brand policy and go to the desk |
| Calls over a phone line | The build calls once in the web chat. A real number needs Legal's approval |

## Risks

| Risk | What we do about it |
|---|---|
| A lost reply leads to a double booking | Intent saved first, one Idempotency-Key per write, one live re-attempt per NDR |
| Customer data in third-party AI logs | Phones, names and addresses are masked. Address replies never go to a model |
| The model promises a discount | It only labels messages. Every reply is a reviewed template |
| Wrong slot from "kal" or "parso" | The full date is always read back before booking |
| "Rescued" rises but RTO does not fall | Hold back 10% of shipments as a control group |
| TMS outage | Writes queue and retry. The customer hears "still being saved", not "done" |
| Only 30 TMS calls a minute | Writes go before polling. All 2,000 brands need more |

## Open questions for the client

1. Does a second re-attempt replace the first? Does an address update alone put the parcel on the next run?
2. Is STOP for one brand or all of Dellivery? We treat it as all. **[assumption]**
3. May we send reminders at night? We hold them from 9 pm to 8 am. **[assumption]** When does each slot start and end?
