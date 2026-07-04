## What to build

Replace the mock database session in `AuditLog` with a real PostgreSQL connection. Set up SQLAlchemy declarative bases, connection strings, and Alembic for database migrations. Modify the FastAPI app to manage database sessions per request.

## Acceptance criteria

- [ ] SQLAlchemy engine and session factory are configured for PostgreSQL.
- [ ] Alembic is initialized and the first migration creates the audit log table.
- [ ] `AuditLog.record()` writes actual rows to the PostgreSQL database.
- [ ] State transitions during an order API request are successfully persisted.
- [ ] Integration tests verify database writes using a test database container or mocked engine.

## Blocked by

- 09-core-api-real-llm.md
