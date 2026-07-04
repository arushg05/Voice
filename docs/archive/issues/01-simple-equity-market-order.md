## What to build
Implement the full end-to-end stack for the simplest case: a basic US Equity Market Order (e.g., "Buy 100 shares of Apple at market"). 

The pipeline should behave as follows:
1. Whisper STT transcribes the voice input.
2. Gemini NLP parses it into a simple equity `ValidatedOrderPayload`.
3. FastAPI receives the payload and passes it to the UI Confirmation Window.
4. The UI waits 20 seconds, displaying the order and reading it back via TTS.
5. On confirmation (or timeout), it passes through a pass-through Risk Gate.
6. The Execution Service routes it to the mocked `ib_insync` broker.
7. The order state transition is immutably logged to PostgreSQL.

## Acceptance criteria
- [ ] User can dictate a simple market order and have it accurately transcribed.
- [ ] NLP successfully outputs a strictly structured `ValidatedOrderPayload`.
- [ ] UI shows a 20-second countdown with visual and TTS readback.
- [ ] Confirmed order hits the mocked `ib_insync` broker API successfully.
- [ ] All state transitions and payload hashes are logged to PostgreSQL.

## Blocked by
None - can start immediately
