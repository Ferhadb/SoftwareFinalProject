# Video recording guide (no experience needed)

Due **Tuesday, Dec 22, 23:59**. Video of **15 minutes or less**, every member speaks, public GitHub repo. This guide says who records what and how. Read sections 1 and 2 first, then only your own part in section 4.

## 1. The simple plan

1. **Each person records their own segment alone, as a separate file.** Nobody has to edit with others live. One person (the editor) joins the files in order.
2. **Do not try to be perfect.** Re-record your own segment as many times as you like. The only rule: segments 5 and 6 are **one uncut recording each** (see section 5). Everything else can be cut and joined.
3. **Read from your notes, but talk slowly.** 3 minutes is about 400 words. Say what you click and why.

### Tools (all free)

| Job | Mac | Windows |
|---|---|---|
| Record screen + voice | QuickTime Player: File, New Screen Recording, click the arrow, choose your microphone | OBS Studio, or Xbox Game Bar (Win+G) |
| Join the files | iMovie or CapCut | Clipchamp or CapCut |
| Speed up waiting (segments 5 and 6) | iMovie / CapCut: select the clip, Speed | Clipchamp / CapCut: Speed |

Use a headset microphone if you have one. Record in a quiet room.

### Before you press record (every time)

- Screen at 1920x1080 if possible. Make text big: browser zoom 125% (Cmd/Ctrl and plus), terminal font 18 pt or more.
- Close chat apps and turn on Do Not Disturb, so no notifications pop up.
- **Never show secrets.** Do not open Render's **Environment** tab, GitHub **Secrets**, or your `.env` file. The Gemini key must not appear on screen. If you show a file, check it first.
- Start each recording by saying your name: "Hi, I'm Hakim, and I'll show the Docker part." Also put your name on screen, for example as the first title card or a sticky note in the corner. The brief requires the name on screen when you start.
- Do a 20 second test recording and play it back: can you read the text and hear yourself?

## 2. Schedule

| Day | Who | What |
|---|---|---|
| Fri Dec 18 | Farhad | Merge the docs PR, then **rehearse segments 5 and 6 once** with Hakim. Render and Actions can be slow, so do not leave this to the last day. |
| Sat Dec 19 | Everyone | Read your part, rehearse once without recording, then record your segment. Send your file to the editor (Drive link). |
| Sun Dec 20 | Farhad + Hakim | Record segments 5 and 6 for real. |
| Mon Dec 21 | Editor | Join the files, check the length (15:00 max), upload, fill in the README timestamps and the video description. Test the link in a private window. |
| Tue Dec 22, morning | Farhad | Submit the TXT file on Moodle. **Do not wait for the evening.** |

Keep the Render service running after you submit, until grades are published.

## 3. Who does what

| # | Segment | Minutes | Presenter |
|---|---|---|---|
| 0 | Introduction and pipeline diagram | 1 | Maryam |
| 1 | Repository tour | 2 | Huseyn |
| 2 | App and Docker | 2 | Hakim |
| 3 | Tests | 2 | Sabuhi |
| 4a | Design patterns: Observer, Singleton, Repository, monads | 1 | Huseyn |
| 4b | Design patterns: Strategy, Factory, Adapter | 1 | Maryam |
| 5 | Commit to production (**uncut**) | 4 | Farhad |
| 6 | Failure and recovery (**uncut**) | 2 | Hakim, with Farhad driving the first minute if needed |
| 7 | Wrap-up: lessons, who did what | 1 | Sabuhi |

Total 15 minutes, so aim for slightly under each time. Swap segments if you prefer, but keep everyone presenting.

## 4. Your segment

### Segment 0: Introduction (Maryam, 1 min)

Show the README top in the browser (GitHub repo page).
Say: team members and what each did (one line each); what SpendSmart does: "type `Uber 12.40`, the app finds the amount and category, checks your budgets, and shows a dashboard"; the stack: Python, FastAPI, Docker, GitHub Actions, Render. Then scroll to the **Pipeline** diagram in the README and walk through it left to right: branch, pull request, CI, merge, CD builds and pushes the image to GHCR, Render deploys, UptimeRobot watches.

### Segment 1: Repository tour (Huseyn, 2 min)

Show on GitHub:
1. **Branches** (repo, Branches): "every feature has its own branch."
2. **Pull requests**, Closed: open two or three, show the review and the green checks.
3. **Commits** page, or **Insights, Contributors**: contributions from all five of us.
4. **Issues**: each task was an issue with an owner.
Then say: the app has static pages (`/login`, `/`) and dynamic API routes (open https://spendsmart-ls03.onrender.com/docs and expand a couple of routes). That covers PW#2.

### Segment 2: App and container (Hakim, 2 min)

Run in a terminal in the project folder:

```bash
uv sync
uv run uvicorn app.main:app --port 8000
```

Open http://localhost:8000, register, add `Starbucks 6.50`, show the category. Stop the server with Ctrl+C. Then:

```bash
cp .env.example .env
docker build -t spendsmart:local .
docker run --rm -p 8000:8000 --env-file .env spendsmart:local
```

Open http://localhost:8000 again. Say what the Dockerfile does: two stages, small final image, runs as a non-root user, has a health check. The build can take minutes the first time: you may speed up or cut this part (only segments 5 and 6 may not be cut). Docker Desktop must be running.

### Segment 3: Tests (Sabuhi, 2 min)

```bash
uv run pytest -q
```

Show that it passes (more than 350 tests). Open `tests/test_e2e.py` and say one test checks the whole demo flow: register, add an expense, cross a budget, see the alert once. Now break one on purpose: in `tests/test_health.py`, change `"db": "ok"` to `"db": "broken"` in `test_health_ok`, save, and run:

```bash
uv run pytest tests/test_health.py -q
```

Show the red failure and read the message. Undo the change:

```bash
git checkout tests/test_health.py
uv run pytest tests/test_health.py -q
```

Show it green again.

### Segment 4a: Patterns, part 1 (Huseyn, 1 min)

For each one: open the file, point at the code, say the problem it solves.

| Pattern | Open | Say |
|---|---|---|
| Observer | `app/core/events.py` and `app/budgets/observers.py` | Creating an expense publishes `ExpenseCreated`. The budget code listens. The expense code never imports budgets, and a failing alert cannot break saving an expense. |
| Singleton | `app/core/config.py`, `get_settings` | `@lru_cache` gives one settings object per process. |
| Repository | `app/repositories/` | All SQL is in one layer, and every query is filtered by user. |
| Maybe / Writer monads | `app/core/monads.py`, `app/expenses/service.py` | Maybe means "a category or nothing", with no crashes. Writer carries a log of the steps while an expense is processed. |

### Segment 4b: Patterns, part 2 (Maryam, 1 min)

| Pattern | Open | Say |
|---|---|---|
| Strategy | `app/ai/base.py`, then `rules.py`, `ml.py`, `llm.py` | Three ways to categorize behind one interface. |
| Factory | `app/ai/factory.py`, `build_categorizer` | The `CATEGORIZER` setting picks the strategy, or a chain: rules, then ML, then LLM. |
| Adapter | `app/ai/llm.py`, `HttpLLMAdapter` and `FakeLLMClient` | The app talks to a simple interface, and the adapter talks to Gemini. Tests use a fake, so no test needs the network. |

### Segment 7: Wrap-up (Sabuhi, 1 min)

Show the README contribution table. Say who did what in one sentence each. Then two or three lessons, for example: CI on PostgreSQL caught a bug SQLite hid; the rollback drill showed `/health` alone does not catch every failure; small pull requests were easier to review. Then thank the viewer.

Segments 5 and 6 are in the next section.

## 5. The two uncut recordings

Rules: **one continuous recording, no cuts.** You may speed up the waiting parts afterwards (2x to 8x). Keep a clock visible: the GitHub Actions timer or the macOS menu bar clock. If you make a mistake, stop and record the whole segment again.

Open these tabs **before** you start, in this order: the GitHub repo, GitHub Actions, the Render dashboard (the Events page, not Environment), the live site https://spendsmart-ls03.onrender.com/login, and (for segment 6) UptimeRobot.

**Arrange a reviewer.** The repo needs one approval to merge. Have a teammate ready to approve the pull request the moment you open it. They can do it from their own computer.

### Segment 5: commit to production (Farhad, about 4 min)

Say each step out loud as you do it.

1. Terminal: create a branch and make a visible change.
   ```bash
   git checkout main && git pull
   git checkout -b feat/video-demo-change
   ```
   Edit `app/web/templates/login.html` line 53: change `Keep the receipt. We keep the count` to `Keep the receipt. We keep the count. Demo!`
   ```bash
   git commit -am "Change the login footer text"
   git push -u origin feat/video-demo-change
   ```
2. GitHub: open the pull request (the yellow banner button). Show the **CI** workflow running, then both checks green (PW#4). Your teammate approves.
3. Click **Merge pull request**. Open **Actions** and show the **CD** workflow running and finishing: it pushes the image to GHCR (PW#6). Then show the package: the repo page, right column, **Packages**.
4. Open Render, then the service, then **Events**. Show the new deploy starting for this commit (PW#7).
5. When it says live, refresh https://spendsmart-ls03.onrender.com/login and show the new text at the bottom of the card.

Afterwards, keep the change (it is harmless) or revert it with a normal pull request.

### Segment 6: failure and recovery (Hakim, about 2 min)

Preparation: the break must pass CI and Render's start-up check (otherwise Render refuses it and nothing visibly fails, which is what happened in our drill A). So the bug makes `/health` fail **three minutes after the app starts**. Make this change on a branch `drill/health-timebomb`, in `app/health.py`:

```python
from time import monotonic
STARTED = monotonic()   # add after VERSION = "0.1.0"

# add as the first lines inside health():
    if monotonic() - STARTED > 180:
        raise RuntimeError("drill: health breaks three minutes after start")
```

Open the pull request, get it approved and merged **at the start of the recording** (so the whole failure is on camera). Then:

1. Say: "I just merged a bad change." Show the CD workflow and the Render deploy going live.
2. Wait. After about three minutes, show the **Render Logs**: the `RuntimeError: drill: health breaks...` traceback and `GET /health 500` lines (PW#8).
3. Show **UptimeRobot**: the monitor turns red (Down). It checks every 5 minutes, so this can take a while. Speed up the wait afterwards.
4. Render, **Events**: click the previous good deploy, then **Rollback**. Say that rollback redeploys the old version without a new build.
5. When it is live, refresh https://spendsmart-ls03.onrender.com/health and show 200 and `"status": "ok"`. Show UptimeRobot back to Up if it has updated.

**Cleanup after recording (important):** `main` still contains the bad code, and the next merge would deploy it again. Immediately open a pull request that reverts it (`git revert <commit>`), get it approved, merge it, and check `/health` is 200. Add a row to the incident log in `docs/runbook.md` with your times.

If something goes wrong (deploy fails, site down): do not panic and do not cut. Keep recording and explain what you see in the Render logs. The brief says a documented failure is better than a late submission.

## 6. Joining, uploading and submitting (the editor)

1. Put the files in one folder in this order: 0, 1, 2, 3, 4a, 4b, 5, 6, 7. Join them in iMovie, CapCut or Clipchamp. For segments 5 and 6, only speed up the waiting parts. Do not cut inside them.
2. Check the total is **15:00 or less**. Note the start time of each segment.
3. Export at 1080p. Upload to YouTube as **Unlisted**, or to Google Drive with "Anyone with the link can view". Open the link in a **private window** to test it.
4. Paste the timestamp table into the video description, and fill in the README table (`Video` section, replace `VIDEO_LINK_HERE` and each `00:00`). Merge that README change.
5. Make a text file `submission.txt` and upload it on Moodle (Final Project Deliverables, Add submission):

```
Group members: Farhad Burjaliyev, Hakim Aliyev, Huseyn, Maryam, Sabuhi
Repository: https://github.com/Ferhadb/SoftwareFinalProject
Video: <your video link>
```

(Use each member's full name.)

## 7. Final checklist

- [ ] Video 15:00 or less, every member presents, names on screen
- [ ] Segments 5 and 6 uncut, clock visible, text readable
- [ ] No secrets visible (Render Environment, GitHub Secrets, `.env`)
- [ ] Video link works in a private window
- [ ] README: video link, timestamp table, live link, CI badge, pipeline diagram, run instructions, patterns, contribution table
- [ ] The bad commit from segment 6 is reverted and `/health` is 200
- [ ] Render service still running; UptimeRobot monitor still on
- [ ] `submission.txt` uploaded before the deadline
