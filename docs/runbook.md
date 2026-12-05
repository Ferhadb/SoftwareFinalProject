# Monitoring and rollback runbook (PW#8, LC12)

Service: SpendSmart on Render. Health check: `GET /health` returns `200 {"status":"ok","db":"ok"}`, or `503 {"status":"degraded","db":"down"}` when the database is unreachable.

## 1. Monitoring

**Internal (Render Logs).** Render dashboard -> service -> **Logs**. Every request logs one line: `GET /expenses 200 12.3ms`. Look for `500` lines and Python tracebacks. Budget alerts log at WARNING.

**External (UptimeRobot).** Free account at uptimerobot.com, then:
1. **Add New Monitor** -> type **HTTP(s)**.
2. URL: `https://spendsmart-ls03.onrender.com/health`, interval **5 minutes**.
3. Alert contacts: the whole team's emails.

The 5 minute ping also keeps the free Render instance from sleeping.

## 2. Incident response

| Step | Action |
|---|---|
| 1. Detect | UptimeRobot email, or `/health` is not 200. Note the **time detected**. |
| 2. Diagnose | Render **Logs**: find the first error. Render **Events**: which deploy came just before it? |
| 3. Decide | If the latest deploy caused it, roll back (do not debug in production). |
| 4. Roll back | Render -> service -> **Events** -> pick the last good deploy -> **Rollback**. |
| 5. Verify | `curl https://spendsmart-ls03.onrender.com/health` returns 200 and `db: ok`; log in and add an expense. Note the **time recovered**. |
| 6. Fix forward | `git revert <bad-sha>` on a branch, open a PR, get a review, merge. Auto-deploy ships the fix. |
| 7. Record | Add a row to the table below. |

Render auto-deploys from `main`. Roll back first, then fix the code, because an open rollback is overwritten by the next merge.

## 3. Drills (do once before the demo)

Render only switches traffic to a new deploy after `/health` (`healthCheckPath` in `render.yaml`) answers 2xx. So a drill must break something that `/health` does not exercise to cause a real outage. We run two short drills.

**Freeze other merges to `main` while a drill runs**, because auto-deploy ships anything merged.

### Drill A: a bad deploy is blocked by the health gate

1. Merge branch `drill/break-health`: `/health` raises in prod only (CI stays green).
2. Render builds it, the health check fails, the deploy is marked failed and the old version keeps serving.
3. Check: Render **Events** shows the failed deploy, `curl /health` is still 200, UptimeRobot stays green.
4. Revert through a PR. This is the rolling-deploy-with-health-gate behaviour from LC12 (blue-green and canary not needed at our scale).

### Drill B: a bad deploy passes the gate but breaks a feature, and we roll back

1. Merge branch `drill/break-feature`: `GET /expenses` raises in prod only. `/health` stays 200, so the deploy goes live.
2. Note the time of the first failing request (`curl -i /expenses` with a token). UptimeRobot does **not** fire: `/health` only checks the app and the database, not real features. Say this gap out loud in the presentation.
3. Roll back in Render (step 4 above). Note the time recovered.
4. Revert through a PR (step 6). Fill in the table.

UptimeRobot polls every 5 minutes, so a real detection time includes up to 5 minutes of polling. Write that next to the recorded MTTR.

## 4. Incident log

MTTR = time recovered - time detected.

| Date | What broke | Detected | Recovered | MTTR | Fix |
|---|---|---|---|---|---|
| (drill) | | | | | |
