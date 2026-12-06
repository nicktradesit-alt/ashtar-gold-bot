# Legal and compliance: drafts for a lawyer to review

**None of this is legal advice.** These are starting drafts so the lawyer meeting is short.
Have a lawyer who knows CFTC/NFA and consumer rules review all of it before taking money.

## Open questions for the lawyer

1. **Who can buy.**
   - Retail CFDs aren't allowed for US residents, and the CFTC has barred Americans who
     solicited US retail clients for unregistered offshore brokers.
   - Can ASHTAR be sold only to non-US buyers? What checks are needed (country gate at checkout,
     terms, refusing US addresses and IPs)?
   - Can the seller live in the US and still sell to non-US buyers?
2. **Trading-advisor registration (CTA).**
   - The software trades automatically on the buyer's own account; it is the same for every
     buyer, and the seller has no account access.
   - Does an exemption (for example CFTC Rule 4.14(a)(9)) apply? Or does placing trades
     automatically count as directing accounts?
3. **The GatesFX affiliate link.** Is it allowed? How must it be disclosed? Does it change the
   answers above?
4. **Marketing.**
   - Hypothetical-performance disclaimer wording (CFTC Rule 4.41 style, used in the app's
     disclosure).
   - No profit promises.
5. **Business setup.** LLC, sales tax and VAT for digital goods, refunds, and limits of liability.

## Drafts in this folder

- `TERMS.md`: terms of sale and licence.
- `REFUND.md`: refund policy.
- The in-app risk disclosure: `src/ashtar_bot/app_static/disclosure.html`. Buyers must accept
  it before the bot will start.
