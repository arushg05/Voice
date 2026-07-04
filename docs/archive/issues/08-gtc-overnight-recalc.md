## Parent
[07-risk-gate-margin-slippage.md](file:///c:/Users/mailt/Documents/Voice/issues/07-risk-gate-margin-slippage.md)

## What to build
Implement safety checks for Good-Til-Cancelled (GTC) orders held overnight.

The pipeline extends as follows:
1. A Celery Beat task wakes up exactly at market open.
2. It queries PostgreSQL for all active, pending GTC conditional orders.
3. It validates the current market liquidity and checks against gap tolerances (comparing previous close to current open).
4. If a gap exceeds the tolerance or liquidity is missing, it cancels the GTC order before any conditions can erroneously fire.

## Acceptance criteria
- [ ] Celery Beat task triggers accurately at market open.
- [ ] System retrieves all active GTC orders from the PostgreSQL database.
- [ ] Validations run properly for gap tolerances against live open pricing.
- [ ] Orders breaching gap limits are safely aborted and logged.

## Blocked by
- 02-basic-price-conditional-order
- 07-risk-gate-margin-slippage
