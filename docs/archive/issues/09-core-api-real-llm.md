## What to build

Create a FastAPI application that acts as the core orchestrator. Expose a REST endpoint that receives a text transcript, passes it to the `ParseService`, processes it through the existing pipeline (with mocked execution and DB), and returns the `ValidatedOrderPayload`. Swap out the mock LLM Protocol with a real integration to the Gemini 1.5 Pro API.

## Acceptance criteria

- [ ] FastAPI application is created with a `POST /api/v1/order/text` endpoint.
- [ ] Endpoint accepts a JSON body containing a text transcript.
- [ ] The `ParseService` uses a real HTTP client connecting to the Gemini 1.5 Pro API.
- [ ] The endpoint returns a valid JSON representation of the `ValidatedOrderPayload`.
- [ ] The existing unit tests for `ParseService` are updated or maintained to run against the real or properly mocked Gemini client.

## Blocked by

None - can start immediately
