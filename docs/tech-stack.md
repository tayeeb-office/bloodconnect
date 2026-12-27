# Tech stack notes

**Used at the 50% stage:** FastAPI, SQLite through Python's own `sqlite3`, and plain HTML pages with a little JavaScript that call the API (no template engine needed). The rest of the table is still a proposal. SQLAlchemy or another way to reach PostgreSQL is a task for the 100% stage.

| Part | Proposal | Why | Other option |
|---|---|---|---|
| Matching engine | Pure Python, no packages | Runs on every laptop, easy to explain in the viva | OR-Tools: rejected, because it would do the CSP for us |
| Backend | FastAPI | Python like the engine, makes the Swagger test page by itself | Flask, Django |
| Frontend | HTML pages from FastAPI (Jinja2) with a little JavaScript | One project, one deploy, no Node.js to learn | React / Next.js: nicer interaction, but a second project to build and deploy |
| Database, local | SQLite | One file, nothing to install | PostgreSQL in Docker |
| Database, online | PostgreSQL on Render | SQLite files are deleted when a free Render service restarts | Another hosted PostgreSQL |
| Database code | SQLAlchemy | Same code for SQLite and PostgreSQL | Raw SQL |
| ML | scikit-learn | Has logistic regression and random forest | none needed |
| Charts | Chart.js | Simple charts for the comparison page | matplotlib images |
| Tests | pytest | Already used | unittest |
| Hosting | Render free tier, auto-deploy from GitHub | Decided in the project plan | Local laptop as backup |

## Render free tier: plan for these limits

From the [Render docs](https://render.com/docs/free), checked 25 December 2026:

- The site sleeps after 15 minutes without visitors, and waking it takes **about one minute**. Open the site a few minutes before the demo.
- A free PostgreSQL database **expires 30 days after it is created**. Create it close to the demo date, not at the start of the 50% stage.
- Files saved on a free service are lost on restart, so SQLite cannot be the online database.

## Still to decide

1. Frontend: HTML templates (proposed) or React?
2. Does the teacher accept ML and A* as extra parts next to the CSP?
