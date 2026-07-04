## What to build

Extend the FastAPI application to accept raw audio uploads. Implement the `stt_service.py` using the local `whisper` library (large-v3 model) to transcribe the audio. The endpoint should pass the transcribed text to the `ParseService` and return the final `ValidatedOrderPayload`.

## Acceptance criteria

- [ ] `stt_service.py` is implemented and wraps the `whisper` library.
- [ ] FastAPI exposes a `POST /api/v1/order/audio` endpoint accepting multipart/form-data audio uploads.
- [ ] Uploaded audio is accurately transcribed by Whisper.
- [ ] The transcribed text seamlessly flows into the `ParseService` and returns a valid order payload.
- [ ] A phonetic dictionary mapping (`phonetic_map.json`) is applied to fix common financial misrecognitions before NLP parsing.

## Blocked by

- 09-core-api-real-llm.md
