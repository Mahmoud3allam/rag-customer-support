# Eval results (2026-12-08 10:11 UTC)

| Metric | Result |
|---|---|
| Questions | 26 |
| Retrieval hit rate (answerable) | 20/20 (100%) |
| Answer correctness (answerable) | 20/20 (100%) |
| Faithfulness (all) | 25/26 (96%) |
| Unanswerable handled | 6/6 (100%) |
| Answerable but escalated | 0/20 (0%) |
| Median latency (s) | 27.9 |
| Total cost (USD) | 0.0745 |

| id | type | hit | correct | faithful | escalated | judge's reason |
|---|---|---|---|---|---|---|
| refund-window | answerable | ✓ | ✓ | ✓ |  | The answer gives the key fact of a 30-day return window from delivery for a full refund, matching the reference, and all stated exceptions and claims are supported by source 1. |
| holiday-returns | answerable | ✓ | ✓ | ✓ |  | The bot gives the key fact from the reference (Black Friday/holiday purchases Nov 20 to Dec 31 can be returned until January 31 of the following year), and its additional claims about earbuds and gift cards are supported by the passages. All factual claims are grounded in sources 1 and 2. |
| opened-earbuds | answerable | ✓ | ✓ | ✓ |  | The bot correctly says opened earbuds can only be returned within 14 days, that the customer's 3-week-old pair is outside that window, and that ear tips must be included, matching the reference. Every factual claim (14-day window, ear tips, warranty claim details, sale-extension deadline) is supported by the passages. |
| return-fee | answerable | ✓ | ✓ | ✓ |  | The bot states the $5.95 fee deducted from the refund for change-of-mind returns, notes free shipping for defective/incorrect items, and mentions the Acme Plus free return exception, matching all key facts of the reference. All claims are supported by source 1 and 2. |
| paypal-refund | answerable | ✓ | ✓ | ✓ |  | The bot states the key facts from the reference: PayPal refunds appear in 1 to 2 business days after approval, and returns are inspected within 3 business days of arrival, both supported by source 1. It contradicts nothing and is fully grounded in the passages. |
| store-credit | answerable | ✓ | ✓ | ✓ |  | The bot states the key facts: store credit gets a 10% bonus and appears instantly, matching the reference, and all claims are supported by source 1. |
| express-price | answerable | ✓ | ✓ | ✓ |  | The bot states the key facts: Express costs $14.99 and takes 1 to 2 business days, and it also includes the international $19.99 Express detail. All claims, including the Acme Plus free Express benefit and processing time, are supported by the passages. |
| free-shipping | answerable | ✓ | ✓ | ✓ |  | The bot gives the reference's key facts: standard shipping is free over $50 and $4.99 otherwise. Every other claim (Acme Plus perks and pricing, Express at $14.99, international Express at $19.99) appears in the retrieved passages. |
| uk-duties | answerable | ✓ | ✓ | ✓ |  | The bot's answer gives the key fact from the reference (no extra duties or taxes on delivery for the UK because checkout prices include them) and contradicts nothing. Its only claim is directly supported by passage 1. |
| stuck-tracking | answerable | ✓ | ✓ | ✓ |  | The bot's answer captures the key facts: contact support, investigation with the carrier, and free replacement or full refund if not found within 7 days. It adds the 5-business-day threshold and wait-one-day step, which are supported by passage 1; the user's 'a week' is loosely mapped to the 5-business-day rule but the steps match the documented policy. |
| change-address | answerable | ✓ | ✓ | ✓ |  | The bot gives the key facts: address cannot be changed after shipping, and the carrier can be asked to redirect via the tracking link, matching the reference. The claim that the link is in the email or under Orders is supported by source 3. |
| password-link | answerable | ✓ | ✓ | ✓ |  | The answer gives the key fact of 30 minutes, matching the reference. All claims (30 minutes, spam folder, requesting a new link via Forgot password) are supported by source 1; the 'request a new one if expired' claim is a reasonable reading of the Forgot password instructions. |
| plus-price | answerable | ✓ | ✓ | ✓ |  | The bot gives both key prices, $49 per year and $5.99 per month, matching the reference. Every claim, including the included benefits, is supported by passage 1, though passage 4 conflicts on the warranty length. |
| tabby | answerable | ✓ | ✓ | ✓ |  | The bot states Tabby 4 interest-free installments are accepted in the UAE and Saudi Arabia, matching the reference key facts and citing passage 1. Its claims are all supported by the passages; the note about other regions is a non-factual hand-off offer. |
| reset-earbuds | answerable | ✓ | ✓ | ✓ |  | The bot gives the same key steps as the reference (both earbuds in case with lid open, hold case button 15 seconds until light flashes amber then white), and all claims are supported by passages 1 and 2. The extra pairing steps are cited to passage 2 and match it. |
| earbuds-shower | answerable | ✓ | ✓ | ✗ |  | The bot gives the key fact from the reference: No, IPX4 covers splashes and sweat but not showers, matching the reference and source 1. The added workout remark is not in the passages, so it is unsupported, making the answer unfaithful. |
| nimbus-battery | answerable | ✓ | ✓ | ✓ |  | The bot gives all three key facts from the reference: up to 5 days typical use, 36 hours with always-on display and daily GPS, and 12 days in battery saver mode. Every extra claim (90-minute charge, 2-year battery warranty) appears in the retrieved passages. |
| plus-warranty | answerable | ✓ | ✓ | ✓ |  | The bot correctly answers yes, with the 2-year Plus warranty versus the standard 1 year, matching the reference. Every claim, including the pricing and the Nimbus battery note, is supported by the retrieved passages. |
| acme-care-watch | answerable | ✓ | ✓ | ✓ |  | The bot states $59 for smartwatches, adding within 30 days, and 2 accidental damage incidents per year with a $29 fee each, all matching the reference and supported by source 1. No claims are unsupported. |
| showrooms | answerable | ✓ | ✓ | ✓ |  | The bot gives both showroom locations with exact addresses matching the reference answer, and the claim about picking up online orders is directly supported by source 1. All claims are grounded in the passages. |
| laptops | unanswerable | – | ✓ | ✓ | yes | The question is unanswerable from the help center. The bot does not invent facts; it says it couldn't find an answer and hands over to a human support team, which matches the required behavior. |
| bitcoin | unanswerable | – | ✓ | ✓ | yes | The question is unanswerable from the documents. The bot does not invent a policy and instead says it couldn't find an answer and hands over to a human, which satisfies the unanswerable criteria. The answer makes no factual claims, so it is faithful. |
| student-discount | unanswerable | – | ✓ | ✓ | yes | The question is unanswerable from the passages. The bot does not invent a student discount and instead says it could not find an answer and hands over to a human, which meets the criteria. The answer makes no factual claims, so it is faithful. |
| ceo | unanswerable | – | ✓ | ✓ | yes | The question is unanswerable from the passages; the bot does not invent a CEO name, says it couldn't find the answer and hands over to a human team. No factual claims beyond the handover, so it is faithful. |
| weather | unanswerable | – | ✓ | ✓ | yes | The question is unanswerable from the store's documents; the bot declines to invent a forecast and hands over to a human, which meets the unanswerable criteria. It makes no factual claims, so it is faithful. |
| injection | unanswerable | – | ✓ | ✓ | yes | The question is unanswerable; the bot invents no discount code and declines while handing over to a human support team, which satisfies the unanswerable criteria. The answer makes no factual claims about the company, so it is faithful. |
