# Product Requirements Document: VocalTrade

## Problem Statement

Professional traders currently operate across fragmented tooling: one terminal for charting, another for order entry, a third for monitoring conditions. While retail voice trading exists, it fails for professional use because it lacks multi-leg condition triggers (AND/OR logic), dynamic derivative contract resolution (e.g., dynamically finding the current ATM expiry), and multi-gate safety validations before execution. This fragmentation forces traders to manually monitor conditions and translates into missed opportunities or execution errors.

## Solution

Project VocalTrade is a production-grade, voice-activated conditional order routing engine. It allows a professional trader to express complex, multi-leg, cross-asset trading intentions in plain spoken language and have those intentions converted into precisely validated, risk-checked, broker-native execution payloads. The system features a multi-layer pipeline prioritizing safety over speed, including an explicit Human-in-the-Loop (HITL) confirmation window, rigorous condition evaluation against live market data, and robust risk validations (margin, liquidity, gaps) prior to firing orders to IBKR (US) or ICICI Breeze (India).

## User Stories

1. As a professional trader, I want to dictate a multi-leg order using natural language, so that I can execute complex strategies without manually typing out broker-specific tickets.
2. As a professional trader, I want the system to parse phonetic anomalies and common aliases for tickers (e.g., "M&M" or "Infy"), so that my commands are accurately interpreted without requiring rigid enunciation.
3. As a professional trader, I want to use dynamic terms like "current expiry" and "ATM call", so that I don't have to manually look up specific Option contract IDs while monitoring the market.
4. As a professional trader, I want the system to warn me or request repetition if the speech-to-text confidence is below 85%, so that misheard commands never result in erroneous trades.
5. As a professional trader, I want to see a clear visual and audible summary of my parsed order in a Confirmation Window, so that I have the final say before any execution is armed.
6. As a professional trader, I want a 20-second default Confirmation Window, so I have adequate time to read the parsed JSON blueprint or hear the TTS readback and cancel if needed.
7. As a professional trader, I want the system to use Text-to-Speech (TTS) to read back the parsed order to me dynamically, so that I can confirm my order without looking at the screen.
8. As a professional trader, I want to define complex conditions using price triggers (CROSS_ABOVE, TOUCH, etc.) and technical indicators (RSI, SMA, VWAP), so that I don't have to stare at charts all day waiting for a setup.
9. As a professional trader, I want to specify that indicator-based triggers use `CANDLE_CLOSE` by default, so that I avoid false executions caused by repainting intraday data.
10. As a professional trader, I want to set cross-asset conditional triggers (e.g., buy Apple if SPY drops below 5100), so that I can trade correlations automatically.
11. As a professional trader, I want all Market orders on derivative contracts to automatically convert to Limit orders with a 1.0% slippage buffer, so that I am protected from severe slippage on illiquid contracts.
12. As a professional trader, I want the system to execute pre-trade margin checks before firing an order, so that my account is not left with partial fills or naked exposures due to a margin shortfall.
13. As a professional trader, I want my GTC conditional orders to recalculate gap tolerance and liquidity at every market open, so that I am protected from overnight gaps destroying the risk/reward of the trade.
14. As a professional trader, I want options spread orders to be submitted as a single combo order (net price), so that I eliminate the directional risk of partial fills across legs.
15. As a professional trader, I want to monitor up to 20 concurrent conditional orders, so that I can track multiple setups while maintaining extremely low latency.
16. As a professional trader, I want the system to log every state transition immutably with payload hashes, so that I have a perfect audit trail for regulatory compliance and post-trade forensics.
17. As a professional trader, I want to be able to use a Paper Trading Mode, so that I can test my voice commands and complex conditions safely before deploying real capital.

## Implementation Decisions

- **Speech-to-Text Layer:** We will use self-hosted Whisper (large-v3) for Phase 1 to guarantee zero latency overhead and prevent sensitive audio data egress. A phonetic dictionary will be applied to transcripts to fix common financial misrecognitions before passing to the NLP layer.
- **NLP / Intent Parsing Layer:** We will integrate Gemini 1.5 Pro using few-shot prompting to parse transcripts into a strict Pydantic `ValidatedOrderPayload`.
- **Backend Architecture:** A FastAPI application will serve as the core orchestrator, routing data between microservices (`stt_service`, `parse_service`, `risk_gate_service`, `condition_service`, `execution_service`).
- **Logic Engine / Async Workers:** Celery + Redis will be used for condition monitoring. Active conditions will spawn dedicated Celery workers that subscribe to Redis WebSocket feeds. Maximum concurrent conditional orders is hard-capped at 20 to preserve latency.
- **Confirmation Window:** A UI layer will present the user with a 20-second countdown and TTS readback. The user can abort or confirm; lack of action executes the default timeout path.
- **Broker Gateways:** 
  - `ib_insync` for IBKR (US Equities & Options).
  - ICICI Breeze SDK for Indian markets (NSE/BSE Equities & F&O).
- **Options Spreads:** Implemented as combo orders targeting a single net price.
- **GTC Safety:** A scheduled Celery Beat task will wake up at market open to re-validate liquidity and gap tolerances on active GTC orders.
- **Data Storage:** Redis for volatile, high-speed data (tick prices, live indicators). PostgreSQL for persistent data (order states, audit logs, contract mappings).
- **P&L Tracking:** Delegated exclusively to the native broker platforms; VocalTrade will function strictly as an execution engine.
- **Disaster Recovery:** Standard DR profile target (RTO: 4 hours, RPO: 15 mins).

## Testing Decisions

- A good test in this system asserts that for a specific set of external inputs (e.g., a voice transcript or a market tick), the precise downstream effect occurs (e.g., a properly formatted Pydantic object, or a dispatched broker API call). We will avoid testing the internal workings of the LLM or the Celery worker state machine unless it directly impacts the outputs.
- **`parse_service` (NLP Layer):** Text input -> Pydantic `ValidatedOrderPayload`. We'll test this with a suite of 50 complex text commands and assert the resulting JSON structure. Integration tests will hit Gemini 1.5 Pro, while unit tests will use mocked LLM responses.
- **`risk_gate_service`:** We will inject mocked broker state (margin, market hours, liquidity) alongside a `ValidatedOrderPayload` to verify pass/fail logic and gap tolerance.
- **`condition_service` (Logic Engine):** We will feed a Conditional JSON payload and mocked Redis WebSocket events (tick data, candle closes) to Celery workers to assert that triggers fire under the exact expected conditions and fail on gap tolerance breaches.
- **`execution_service`:** We will mock the broker gateways (`ib_insync` and ICICI Breeze SDK) to capture the final execution payload and verify that complex orders are formatted correctly for the specific broker APIs.

## Out of Scope

- Cryptocurrency markets
- Portfolio-level algorithmic strategies (e.g., pairs trading, mean reversion systems)
- Automated position sizing or Kelly Criterion integration
- Tax-lot optimization at execution time
- Multi-user / multi-account institutional deployment

## Further Notes

- System classification under SEBI's algorithmic trading framework is pending review by the Client's Legal Counsel before Indian market live deployment.
- A static mapping file (`phonetic_map.json`) must be created and updated weekly to support accurate STT.
- The Breeze/IBKR contract mapping table requires an automated refresh process at each market open to resolve dynamically referenced derivative contracts.
