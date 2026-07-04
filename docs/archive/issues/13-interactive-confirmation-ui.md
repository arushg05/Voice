## What to build

Build a lightweight web frontend (served statically by FastAPI) that listens for order parsing events. It should display a 20-second visual countdown, read the order aloud using the browser's native `SpeechSynthesis` API, and allow the user to click Confirm or Abort to trigger execution.

## Acceptance criteria

- [ ] FastAPI serves a basic HTML/JS interface.
- [ ] The UI connects to the backend via WebSocket or polling to receive parsed `ValidatedOrderPayload` data.
- [ ] The UI displays a clear 20-second countdown timer upon receiving an order.
- [ ] The UI uses the native browser Text-to-Speech API to read the order aloud.
- [ ] User interaction (Confirm/Abort) sends the final decision back to the FastAPI backend to trigger execution or cancellation.

## Blocked by

- 09-core-api-real-llm.md
