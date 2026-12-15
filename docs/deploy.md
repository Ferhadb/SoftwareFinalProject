# Deploying to Render (PW#7, LC12)

A push to `main` runs the CD workflow. It runs the project checks, publishes the image to GHCR, then calls the Render deploy hook for that commit. Render builds the repo's `Dockerfile` from the same commit.

## One-time setup (Blueprint, fastest)

1. Sign in at render.com with GitHub and allow access to `Ferhadb/SoftwareFinalProject`.
2. **New +** -> **Blueprint** -> pick the repo -> branch `main`. Render reads `render.yaml` and creates:
   - Web service `spendsmart` (Docker, free plan, health check `/health`, auto-deploy off)
   - Postgres `spendsmart-db` (free plan)
3. Click **Apply**. The first build takes a few minutes.
4. Open `https://spendsmart-ls03.onrender.com/health` (our live URL; Render adds a suffix if the name is taken). Expect `{"status":"ok","db":"ok",...}`.

### Without the Blueprint (manual)

**New +** -> **Web Service** -> *Build and deploy from a Git repository* -> this repo -> **Runtime: Docker** -> branch `main` -> Auto-Deploy **Off** -> Health Check Path `/health`. Create a Postgres (**New +** -> **PostgreSQL**) and add the environment variables below.

### Configure the deploy hook

1. In the Render dashboard, open the SpendSmart service and go to **Settings → Deploy → Deploy Hook**.
2. In GitHub, go to **Settings → Secrets and variables → Actions** and save the hook URL as the repository secret `RENDER_DEPLOY_HOOK_URL`. Keep the URL out of the repository and logs.
3. For an existing Blueprint-managed service, confirm **Auto-Deploy** shows **Off** in Render after the Blueprint syncs.

If the secret is missing, the workflow skips the hook and smoke check with a message in the log. If the Render hostname changes, update `RENDER_HEALTH_URL` in `.github/workflows/cd.yml`.

## Environment variables

| Key | Value | Notes |
|---|---|---|
| `APP_ENV` | `prod` | The app refuses to start in prod without a real `JWT_SECRET` |
| `JWT_SECRET` | random string | The Blueprint generates it. Never commit it |
| `DATABASE_URL` | Render Postgres connection string | `postgres://` is rewritten to the psycopg driver automatically |
| `CATEGORIZER` | `rules` (or `chain`) | `chain` runs rules → ML → LLM; without `LLM_API_KEY` the LLM step is skipped |
| `LLM_API_KEY` | Gemini API key (Google AI Studio) | Only for `llm` / `chain`. Set it in the Render dashboard, never in `render.yaml` or the repo |
| `LLM_MODEL` | optional | Default `gemini-3.5-flash-lite`. `LLM_BASE_URL` and `LLM_TIMEOUT_SECONDS` (default 3) can be changed the same way |
| `LOG_LEVEL` | `INFO` | |

## Verify

After merging to `main`, open the CD run and confirm the checks, GHCR publish, and Render deploy jobs pass. The smoke check waits about ten minutes for `/health` to return HTTP 200 with `"db":"ok"` and an `X-Deploy-Commit` header matching the run's commit. Confirm the same commit is live in the Render dashboard.

To inspect the health response manually, including the commit header, run

```bash
curl -fsSi https://spendsmart-ls03.onrender.com/health
```

Then open the site, register, add `Starbucks 6.50`, and check the **Logs** tab for the request lines.

## Free tier notes

- The service sleeps after about 15 minutes idle; the first request after that takes 30-60 s. The UptimeRobot monitor (see `runbook.md`) pings every 5 minutes. Open the app a few minutes before presenting.
- Free Postgres expires after about 30 days. If it is created too early it can vanish before the demo: create it around Nov 25 or later, or use an external free Postgres and set `DATABASE_URL`.
- The disk is not persistent, so never use SQLite in production.

## Rollback

See `runbook.md`.
