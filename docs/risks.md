# Risks (LC03)

Risks we met during the project, what we did about each, and where the evidence is.

| Risk | What happened or could happen | What we did | Evidence |
|---|---|---|---|
| SQLite hides Postgres errors | A 14-digit amount passed on SQLite but overflows `Numeric(12,2)` on Postgres, so production would return 500. | CI runs the tests on PostgreSQL 16 as well as SQLite; amounts are validated to 12 digits at the API. | PR 72, `.github/workflows/ci.yml` |
| Health check is too shallow | In rollback drill B, `GET /expenses` was broken in production while `/health` stayed 200, so UptimeRobot never fired. | Wrote the finding in the runbook; `/health` checks the DB, and the demo flow is run by hand after each deploy. | `docs/runbook.md`, PRs 63 and 64 |
| A bad deploy reaches users | Drill A broke `/health` in production. | Render's health gate refused to switch traffic, and the old version kept serving. CD deploys only after the image is published. | `docs/runbook.md`, `.github/workflows/cd.yml` |
| ML model too big for the image | scikit-learn adds about 195 MB to the Docker image. | Raised the image size limit to 450 MB (NFR4); the model trains in the background at startup so boot is not delayed. | `docs/requirements.md` NFR4, PR 74 |
| LLM is slow or down | The provider can time out (4% of calls did at 3 s in our test) or the key can be missing. | Any LLM failure returns Nothing and the expense is saved as `Other`; the LLM is the last step of the chain, so it only sees what rules and ML could not decide. | `app/ai/llm.py`, `docs/ml.md` |
| Free Render tier sleeps | The first request after about 15 minutes idle takes 30 to 60 seconds. | UptimeRobot pings `/health` every 5 minutes; open the app before presenting. | `docs/deploy.md` |
| Schema changes on a live database | Tables come from `create_all`, with no migrations (out of scope), so a changed column does not update an existing database. | Kept the model stable after the first deploy; a change needs a manual `ALTER` or a fresh database. | `docs/TECH_TASK.md` section 12.3 |
| Work blocked on another member | Features depend on the repository layer and shared contracts. | Contracts and the repository layer were merged first (M1); each member owned separate folders. | `docs/TECH_TASK.md` sections 1 and 13 |
