# SpendSmart

[![CI](https://github.com/Ferhadb/SoftwareFinalProject/actions/workflows/ci.yml/badge.svg)](https://github.com/Ferhadb/SoftwareFinalProject/actions/workflows/ci.yml)

Expense tracker with AI categorization, budgets and analytics. Type `Uber 12.40`, get a category, a budget warning and a dashboard.

Built for UE606 Software Engineering (UFAZ). Stack: **Python 3.12, FastAPI, uv, pytest, Docker, GitHub Actions, GHCR, Render**.

## Video

**Presentation video:** https://drive.google.com/drive/folders/1gSI37vgLLRXd865pYadva0KYDLvMZgqg?usp=sharing

| Segment | Timestamp |
|---|---|
| Introduction and pipeline | 00:00 |
| PW#1–2 Repo and app | 00:58 |
| PW#2, 5 App and Docker | 02:09 |
| PW#3 Tests | 03:31 |
| Design patterns | 04:27 |
| PW#4–7 Commit to production | 06:02 |
| PW#8 Failure and recovery | 08:43 |
| Wrap-up | 12:16 |

**Live demo:** https://spendsmart-ls03.onrender.com (API docs at `/docs`, health at `/health`). The free Render instance may take a few seconds to wake up.

| Sign in | Dashboard |
|---|---|
| ![Login page](docs/img/login.png) | ![Dashboard](docs/img/dashboard.png) |

## Features

- Type `Uber 12.40` and get the amount, merchant and category filled in.
- Categorizers: keyword rules, an ML model (TF-IDF + logistic regression), an LLM (Gemini), or a chain of all three. Set with `CATEGORIZER` (`rules`, `ml`, `llm`, `chain`); the LLM needs `LLM_API_KEY`. The chain is right on 85.9% of the seed expenses ([docs/ml.md](docs/ml.md)). You can always correct a category by hand.
- Monthly budget per category, with a status of `ok`, `warning` (80%) or `exceeded` (100%) and one alert per level per month.
- Dashboard with the month total, split by category, a 6 month trend, budgets and alerts.
- Every query is scoped to the signed-in user.

## Run

```bash
uv sync                              # install deps
uv run uvicorn app.main:app --reload # http://localhost:8000/docs
uv run pytest                        # tests
uv run ruff check .                  # lint
```

Then open http://localhost:8000, create an account and add an expense. Copy `.env.example` to `.env` to change settings; without one the app uses a local SQLite file.

With Docker (app plus PostgreSQL): `cp .env.example .env && make up`, then open http://localhost:8000.

## API

All routes except `/health` and `/auth/*` need `Authorization: Bearer <token>` from `POST /auth/login`. Full details are in Swagger at `/docs`.

| Area | Routes |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| Expenses | `POST /expenses` (free text or fields), `GET /expenses?month=&category=`, `GET/PATCH/DELETE /expenses/{id}` |
| Budgets | `GET /budgets`, `PUT/DELETE /budgets/{category}`, `GET /budgets/status?month=`, `GET /alerts` |
| Analytics | `GET /analytics/summary`, `/by-category`, `/trend`, `/top-merchants` |

## Project layout

```
app/
  auth/ expenses/ budgets/ analytics/   router -> service -> repository per feature
  ai/            categorizers (rules, ml, llm) and the factory
  core/          settings, DB, monads, event bus, logging
  repositories/  data access, every query scoped by user
  web/           dashboard and login pages
tests/           unit, API and end-to-end tests (tests/test_e2e.py)
docs/            requirements, UML, AI and analytics notes, deploy, runbook
```

## Commands

Run these commands from the repository root. Use `make` or `make help`
to list available commands.

| Command | Purpose |
|---|---|
| `make install` | Install dependencies with uv |
| `make run` | Start the development server |
| `make test` | Run tests with coverage on in-memory SQLite by default |
| `make test-pg` | Run the same tests and coverage threshold against PostgreSQL 16 |
| `make lint` | Check application and test code with Ruff |
| `make format` | Format application and test code |
| `make check` | Run lint, formatting checks, and tests |
| `make docker-build` | Build the `spendsmart:local` image |
| `make docker-run` | Run the image on port 8000 using `.env` |
| `make up` | Build and start the Compose services |
| `make down` | Stop the Compose services |
| `make logs` | Follow the Compose application logs |
| `make clean` | Remove generated test, lint, and Python caches |

Docker commands require Docker to be running.
`make docker-run` also requires a local `.env` file.
Compose commands require `docker-compose.yml`.

`make test-pg` starts the database in the separate `spendsmart-test` Compose
project and connects over `127.0.0.1:5433`. To stop it, run

```bash
docker compose -p spendsmart-test --env-file .env.example \
  -f docker-compose.yml -f docker-compose.test.yml down
```

Use only a disposable database if you set `TEST_DATABASE_URL` yourself. The test
fixture drops and recreates the application's tables for each test.

## Docs

[Requirements](docs/requirements.md) · [UML](docs/UMLs.md) · [AI and analytics](docs/ai-analytics.md) · [ML results](docs/ml.md) · [Deploy](docs/deploy.md) · [Risks](docs/risks.md) · [Monitoring and rollback runbook](docs/runbook.md) · [Technical task](docs/TECH_TASK.md)

## Team and contributions

| Member | What they built |
|---|---|
| Farhad | App skeleton and `/health`, settings (Singleton), DB, models and repository layer, core utils (monads, event bus, logging), Render deploy, monitoring and rollback runbook, PostgreSQL CI, dashboard on the real API |
| Hakim | CI workflow, Dockerfile, docker-compose with PostgreSQL, CD to GHCR, Makefile |
| Huseyn | Auth (register, login, JWT), expenses CRUD and text parser, budgets and status, budget alerts (Observer) |
| Maryam | Seed dataset, rules, ML and LLM categorizers with the factory (Strategy, Factory, Adapter), analytics endpoints |
| Sabuhi | Dashboard UI, requirements and user stories, UML diagrams, README, end-to-end and health tests |

Every task was a GitHub issue, a branch and a reviewed pull request; the commit history shows each member's work.

## Where each PW appears

| PW | Technology | In this repo |
|---|---|---|
| 1 | Git, branches, GitHub | Feature branches, PRs with review, no direct push to `main` |
| 2 | Web app | FastAPI app in `app/` (Swagger at `/docs`) |
| 3 | pytest | `tests/` |
| 4 | CI | `.github/workflows/ci.yml` |
| 5 | Docker | `Dockerfile` |
| 6 | CD, GHCR | `.github/workflows/cd.yml` |
| 7 | Render deploy | CD deploys to Render after the image is published (see `docs/deploy.md`) |
| 8 | Monitoring, rollback | `/health`, Render logs, UptimeRobot, rollback demo |

## Where each lecture appears

| Lecture | Concept | In this project |
|---|---|---|
| LC01–02 | SDLC, Agile, Scrum | Milestones M1 to M4 in `docs/TECH_TASK.md`, one GitHub issue per task |
| LC03 | Planning, risks, collaboration | Task split per member, risk table in `docs/risks.md` |
| LC04 | Requirements | User stories in `docs/requirements.md` |
| LC05 | Architecture, cohesion/coupling | Layered: router, service, repository. One module per owner |
| LC06 | UML | Component, sequence and class diagrams in `docs/UMLs.md` |
| LC07 | OOP, design patterns | Strategy, Factory, Adapter, Observer, Singleton (below) |
| LC08 | Monads | `Maybe` in the categorizer pipeline, `Writer` for the audit log |
| LC09 | Testing/QA | Unit, integration and regression tests in CI; rollback test |
| LC10 | SCM, workflows, CI | Branch per feature, code review, automated build |
| LC11 | Refactoring, maintenance | `ruff` in CI, refactor commits kept separate |
| LC12 | Deployment, DevOps | CI/CD, deploy from `main`, continuous monitoring, rollback |

## Design patterns (LC07/LC08)

| Pattern | Used for | Where |
|---|---|---|
| Strategy | Swappable categorizers: rules, ML, LLM | [`app/ai/`](app/ai) |
| Factory | Builds the configured categorizer | [`app/ai/factory.py`](app/ai/factory.py) |
| Adapter | Wraps the external LLM provider (`HttpLLMAdapter`) | [`app/ai/llm.py`](app/ai/llm.py) |
| Observer | A new expense notifies the budget alert handler | [`app/core/events.py`](app/core/events.py), [`app/budgets/observers.py`](app/budgets/observers.py) |
| Singleton | App settings | [`app/core/config.py`](app/core/config.py) |
| Repository | All SQL lives in one layer | [`app/repositories/`](app/repositories) |
| Maybe monad | Categorizer returns a category or nothing, with no crashes | [`app/core/monads.py`](app/core/monads.py) |
| Writer monad | Collects an audit log while processing an expense | [`app/core/monads.py`](app/core/monads.py), [`app/expenses/service.py`](app/expenses/service.py) |

## Architecture

Router, service, repository per feature. The expense service parses and categorizes the text, saves it, then publishes `ExpenseCreated`; the budget observer listens and writes alerts, so expenses never import budget code. Diagrams: [`docs/UMLs.md`](docs/UMLs.md).

```mermaid
flowchart LR
  B[Browser dashboard] -->|HTTP + JWT| R[Routers]
  R --> S[Services]
  S --> P[Repositories] --> D[(SQLite / PostgreSQL)]
  S -->|text| C[Categorizer chain: rules, ML, LLM]
  S -->|ExpenseCreated| E[Event bus] --> O[Budget alert observer] --> P
```

## Pipeline: commit to production

```mermaid
flowchart LR
  A[Branch + commit] --> B[Pull request]
  B --> C{CI: ruff, format,<br/>tests on SQLite + PostgreSQL}
  C -- fails --> B
  C -- passes + 1 review --> D[Merge to main]
  D --> E[CD: checks, build image,<br/>push to GHCR]
  E --> F[Render deploy hook]
  F --> G{Health check<br/>/health}
  G -- fails --> H[Old version keeps serving]
  G -- passes --> I[Live on Render]
  I --> J[UptimeRobot pings /health every 5 min]
```

- **CI** (`.github/workflows/ci.yml`): on every PR and push to `main`: ruff, format check and tests on SQLite, plus the tests on PostgreSQL 16. Both jobs are required checks, so a failing PR cannot be merged.
- **CD** (`.github/workflows/cd.yml`): on `main`, runs the checks, publishes the image to GHCR, then calls the Render deploy hook and smoke-checks `/health`. Render only switches traffic when `/health` passes.
- **Monitoring:** every request is logged with method, path, status and duration in Render Logs; UptimeRobot pings `/health` every 5 minutes and emails the team.
- **Rollback:** Render, Events, previous deploy, Rollback. Two drills and their timings are in [`docs/runbook.md`](docs/runbook.md); known risks are in [`docs/risks.md`](docs/risks.md).

## Branching rules

- `main` is protected. Work on `feat/*`, `fix/*`, `ci/*`, `docs/*`, `test/*`.
- Open a PR, have another member review it, then merge.
- Small commits with clear messages.
