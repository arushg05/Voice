## Parent
[01-simple-equity-market-order.md](file:///c:/Users/mailt/Documents/Voice/issues/01-simple-equity-market-order.md)

## What to build
Enable the execution of dynamically resolved option contracts (e.g., "Buy 10 ATM calls of Apple current expiry").

The pipeline extends as follows:
1. NLP extracts dynamic derivative terms rather than expecting specific contract IDs.
2. The Backend resolves relative terms ("ATM", "current expiry") into explicit Option Contract IDs via an automated contract mapping system.
3. An automated mapping table refresh process is established for IBKR/Breeze at market open.
4. The Execution Service successfully formats and dispatches the options contract order to the broker.

## Acceptance criteria
- [ ] NLP handles dynamic derivative terms gracefully.
- [ ] Backend lookup automatically maps dynamic terms to explicit contract IDs using current spot price / expiry calendar.
- [ ] Automated refresh job updates the derivative contract mapping database at market open.
- [ ] Options contract executes correctly via the mocked Execution Service.

## Blocked by
- 01-simple-equity-market-order
