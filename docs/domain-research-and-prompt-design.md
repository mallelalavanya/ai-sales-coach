# Domain Research and Prompt Design

## Buyer Conversations

Buyers typically ask about asking price, viewing availability, property condition, local schools, transport, service charges, lease length, council tax, chain status, seller flexibility, and whether offers below asking will be considered. Serious buyers often mention mortgage agreement in principle, deposit size, preferred move date, current property status, specific constraints, and willingness to book a viewing quickly.

Common buyer objections include price being too high, uncertainty about mortgage affordability, concerns about repairs, commute, school catchment, lease restrictions, noisy roads, slow solicitors, and fear of overpaying. Casual enquirers ask broad questions, avoid timing or budget detail, and resist booking a viewing.

Good next moves:

- Opening: confirm the property and ask what prompted the enquiry.
- Qualification: ask budget, mortgage position, chain status, and move timing.
- Discovery: ask must-haves versus trade-offs.
- Objection handling: acknowledge the concern, ask for the source of hesitation, then use comparables, condition details, or viewing context.
- Appointment setting: offer two concrete viewing slots.
- Closing: confirm the next action and send a written recap.

## Vendor Conversations

Vendors usually ask what their property is worth, how quickly it can sell, what fees the agent charges, how the agent markets homes, what happens if the home is already listed, and how disruptive viewings will be. Their anxieties cluster around overpricing, underselling, long time on market, weak buyer quality, agent fees, and uncertainty about the onward move.

Signals that a vendor is ready to instruct include a clear reason for selling, a target move date, dissatisfaction with the current agent, mention of time already on market, request for valuation, questions about contract terms, and willingness to discuss keys, photos, or marketing launch timing.

Good next moves:

- Opening: identify property address, selling motivation, and current status.
- Discovery: ask ideal move date, onward purchase status, and previous valuation/listing history.
- Objection handling: respond to fee or valuation concerns with evidence and a marketing plan.
- Appointment setting: book a valuation at the property.
- Closing: recap valuation appointment details and documents needed.

## Prompt Structure

The backend prompt uses a compact system prompt with:

- Role: expert real-estate sales coach listening live.
- Fixed stage taxonomy: opening, qualification, discovery, objection handling, appointment setting, closing, follow-up.
- Sentiment taxonomy: cold, neutral, warm, hot, anxious, resistant, frustrated.
- Coaching rules that require grounding in the latest customer signal and one specific next move.
- Output contract: JSON only, so the UI can update predictably.

The rolling transcript is sent as the user message, capped to the most recent turns for latency and cost. The prompt asks for `stage`, `sentiment`, `next_move`, and `rationale`. That shape keeps the model focused on the call moment rather than generating a long sales script. The rationale is shown in the UI to verify the suggestion is grounded in a real buyer/vendor signal.

For post-call summary, the same domain prompt is reused with a different output contract: `key_points`, `objections`, `commitments`, and `recommended_next_steps`. Reusing the same role and rules keeps the summary aligned with the live coaching behavior.
