## Parent
[03-dynamic-options-contract.md](file:///c:/Users/mailt/Documents/Voice/issues/03-dynamic-options-contract.md)

## What to build
Implement the capability to route options spreads as single net-price combo orders (e.g., "Buy an Apple bull call spread 150/155 at 2.00 limit"). 

The pipeline extends as follows:
1. NLP parses multiple legs for standard option spreads.
2. The system confirms the legs in the UI Confirmation Window as a single block.
3. The Execution Service takes the multi-leg payload and constructs a single `ib_insync` or Breeze net-price combo order, completely eliminating the directional risk of partial fills across legs.

## Acceptance criteria
- [ ] NLP accurately structures a multi-leg spread payload.
- [ ] Execution Service correctly translates the payload into a net-price Combo Order for the broker APIs.
- [ ] Manual review verifies that the combo order APIs are consumed properly and no single-leg market orders are accidentally fired.

## Blocked by
- 03-dynamic-options-contract
