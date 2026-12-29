# AGENTS.md: rules for working on the V-Vet backend

This file is for developers and the AI coding tools they use (Claude, Codex, Cursor, Copilot).
Read it before changing anything in `backend/`. If code and this file disagree, ask before
changing either.

## Stack

- Python 3.10 (the production Docker image), FastAPI, SQLModel, Alembic, PostgreSQL (Supabase in production)
- WhatsApp Cloud API: text, interactive lists and buttons, and WhatsApp Flows (forms)
- OpenAI, called only through `app/assistant/client.py`
- `uv` for dependencies, `ruff` for linting and formatting, `pytest` for tests

## Commands

Run these from the `backend` directory.

| What | Command |
|---|---|
| Install dependencies | `uv sync` |
| Run the server | `uv run fastapi dev app/main.py` |
| Run the tests (Docker Desktop must be running) | `uv run pytest` |
| Fix lint problems and format the code | `bash scripts/format.sh` |
| Check lint, formatting and types | `bash scripts/lint.sh` |
| Create a migration | `uv run alembic revision --autogenerate -m "describe the change"` |

CI (`.github/workflows/ci.yml`) runs `ruff check`, `ruff format --check` and `pytest` on every
pull request. A pull request can't be merged until they pass.

## Where things live

| Path | What it holds |
|---|---|
| `app/api/routes/` | HTTP endpoints, including the WhatsApp webhook (`whatsapp.py`) and cron triggers (`cron.py`) |
| `app/services/whatsapp/pipeline.py` | Routes every incoming WhatsApp message: button and list taps, form submissions, text and voice |
| `app/assistant/` | The AI assistant. `router.py` picks the guest or farmer agent, `farmer/tools.py` holds the tools the agent may call, `farmer/prompt.md` is its prompt, `state.py` tracks which flow a farmer is in |
| `app/flows/` | Step-by-step flows (register animal, record birth or death, report sickness, my animals). `FLOW_REGISTRY` in `__init__.py` lists them |
| `app/services/` | Business logic with no WhatsApp or AI code in it, for example `sickness.py` and `triage.py` |
| `app/models/` | One file per table. `__init__.py` re-exports every model |
| `app/crud.py` | Database reads and writes shared across the app |
| `app/cron/` | Scheduled jobs, such as outcome follow-ups |
| `app/data/` | Districts, WhatsApp Flow form definitions (`flows/*.json`) and triage signs (`triage/signs.json`) |
| `app/alembic/versions/` | Database migrations |
| `tests/` | Tests, laid out like `app/` |


## Code style

- **Clarity over brevity.** Write code a new developer understands on first reading. No clever
  one-liners, no unnecessary abstractions.
- Small functions with plain names that say what they do.
- Business logic goes in `app/services/`, not in routes, flows or agent tools. Flows and tools
  collect input and call a service.
- Use `logging`, never `print`, in app code.
- Messages to farmers: short, simple English, one question at a time. Many farmers read English
  as a second language.
- Before committing, run `bash scripts/format.sh`, then `bash scripts/lint.sh`.

If a change could affect any of these, say so in the pull request and ask Godfrey for review.

## Database

- Every schema change needs an Alembic migration in the same pull request. Read the generated
  migration before committing: autogenerate can miss or misread changes.
- Never edit a migration that has already run in production. Add a new one instead.
- Migrations must work on an empty database. The tests build the schema from them.
- Never run scripts, migrations or tests against the production database from your machine.

## Tests
- Every change needs a test. A bug fix needs a test that fails without the fix.
- Tests run against a throwaway Postgres container that `tests/conftest.py` starts. They never
  use the database in `.env`.
- Tests must pass without `.env` and without network access. Mock WhatsApp, OpenAI, email and
  Supabase Storage. Never send a real message, email or upload from a test.
- `*_db.py` tests roll back their changes after each test. Follow the pattern in
  `tests/assistant/farmer/test_register_animal_db.py`.

## Secrets and farmer data

- Never commit `.env`, keys, tokens or passwords. Settings come from `app/core/config.py`.
- Never paste farmer data (names, phone numbers, locations, animal records) or keys into AI
  tools, including the one you are using now. Use made-up examples.
- Never log passwords, tokens or full message contents with personal details.
- Never commit files with real farmer data, such as CSV exports.

## WhatsApp limits to design around

- At most 3 reply buttons and 10 list rows per message. Long lists need a "Show more" row.
- Outside 24 hours since the farmer's last message, only Meta-approved templates can be sent.
  Follow-ups and reminders need templates.
- After changing a form in `app/data/flows/*.json`, republish it in WhatsApp Manager.
- Only JPEG and PNG photos work. HEIC photos from iPhones never reach the webhook.
- Meta may send the same message more than once. Handling a message twice must not create
  two records.

## For AI coding tools

- Make the smallest change that does the job. Don't refactor or reformat code you weren't
  asked to touch.
- Don't add dependencies without saying why in the pull request.
- Only commit files the developer changed or named. Ask before adding untracked files.
- Don't push to `main`. Work on a branch and open a pull request.
- If you're unsure about a safety rule, a migration or anything that affects farmers, stop
  and ask.
