# Deploying: Neon + Vercel

About 20 minutes, all on free plans with no card. The API and the web app are two Vercel
projects from the same repository. Order matters: database → API → web → wire CORS back to the
web URL → verify.

You need the GitHub repo, a Groq API key (`GROQ_API_KEY` from your `.env`), and accounts on
[Neon](https://neon.com) and [Vercel](https://vercel.com) (sign up with GitHub for both). Both
projects deploy from `main`, so merge your changes first.

## 1. Database: Neon

1. **Create project**:
   * Name: `support-agent`
   * Region: **AWS US West 2 (Oregon)**. The API runs in Vercel's `pdx1` (Portland), the same AWS
     region ([`apps/api/vercel.json`](../apps/api/vercel.json)); if you change one, change both.
   * Postgres **17**, if a version is offered. Leave the other services (storage, functions,
     auth…) off.
2. Project dashboard → **Connect** → turn **Connection pooling off** → copy the string:

   ```
   postgresql://neondb_owner:...@ep-xxx-yyy.us-west-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require
   ```

   The default database `neondb` is the one to use. The pooled string also works.

## 2. Prepare the database (once, from your machine)

A Vercel function has no boot phase to set up a database in, so do it from the repo:

```bash
cd apps/api
DATABASE_URL='<the Neon string>' uv run db-prepare
```

It enables `pgvector`, creates the tables, indexes the knowledge base (~1–2 minutes) and seeds
the demo customers, then prints `db-prepare: migrated, indexed, seeded 9 demo customers`. It is
idempotent: re-run it after changing `apps/api/knowledge_base/`, and to reset the demo.

## 3. API: Vercel project `apps/api`

1. Vercel → **Add New… → Project** → import the repository.
2. **Project Name**: e.g. `support-agent-api`. It becomes the URL, so pick something unique.
3. **Root Directory → Edit → `apps/api`**. Vercel detects **FastAPI** from
   [`app.py`](../apps/api/app.py); leave the build settings at their defaults.
4. **Environment Variables**:

   | Key | Value |
   |---|---|
   | `DATABASE_URL` | the Neon string from step 1 |
   | `GROQ_API_KEY` | your Groq key |
   | `CORS_ORIGINS` | `http://localhost:3000` for now; replaced in step 5 |
   | `ENV` | `production` |
   | `TRUSTED_PROXY_HOPS` | `1` |
   | `DEMO_MODE` | `true` |
   | `CHAOS_ENABLED` | `true` |
   | `LOG_LEVEL` | `INFO` |

5. **Deploy**. The build installs the dependencies, then runs
   [`scripts/vercel_build.py`](../apps/api/scripts/vercel_build.py), which bundles the embedding
   model; its log line reads `vercel build: BAAI/bge-small-en-v1.5 bundled in model_cache/ (67 MB)`.
6. Copy the **production domain** from the project page (**Domains**), e.g.
   `https://support-agent-api.vercel.app`. Use that one, not a per-deployment URL: those are
   behind Vercel's login. Open `<domain>/readyz`; it should say
   `"status":"ready","database":true`.

## 4. Web: Vercel project `apps/web`

1. **Add New… → Project** → import the same repository again.
2. **Project Name**: e.g. `support-agent-web`.
3. **Root Directory → Edit → `apps/web`**. Vercel detects Next.js and the npm workspace; leave
   the build and install commands at their defaults.
4. **Environment Variables**: `NEXT_PUBLIC_API_URL` = the API domain from step 3, with no
   trailing slash. The build fails on purpose if this is missing: the URL is compiled into the
   page and its security policy.
5. **Deploy**, then copy this project's production domain.

If you change `NEXT_PUBLIC_API_URL` later, **Redeploy** the web project: it is read at build time.

## 5. Point the API at the web app

API project → **Settings → Environment Variables** → edit `CORS_ORIGINS` → the web production
domain (no trailing slash) → **Save**. Then **Deployments** → the latest one → **⋯ → Redeploy**:
environment changes apply from the next deployment. Several origins are comma-separated. Vercel
*preview* URLs are not allowed on purpose; only production is.

## 6. Groq: enable the server voice (one time)

Open <https://console.groq.com/playground?model=canopylabs/orpheus-v1-english> and accept the
model's terms. Until then voice replies use the browser's own speech synthesis. Everything else
works either way. New API instances pick the change up automatically.

## 7. Verify

From the repo:

```bash
cd apps/api
uv run deploy-smoke --api https://<api-domain> --web https://<web-domain>
```

Every line should say `PASS`. The check spends about three model calls. If the
*Client address* line fails, it prints the `TRUSTED_PROXY_HOPS` value to set on the API project.

Then open the web domain and run through *Try it in a minute* in the README. The mic needs HTTPS,
which Vercel provides.

## Before recording the demo

* Open the web domain a minute early: the first request starts an API instance and wakes the
  database (a few seconds each).
* Reset the demo customers if you've already used them:
  `curl -X POST https://<api-domain>/api/demo/reset`.
* Use headphones for voice, so the agent's voice doesn't trigger an interruption.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Page stuck on *Waking server*, then *Server unreachable* | The API deployment failed or crashed: API project → **Logs**. A wrong `NEXT_PUBLIC_API_URL` looks the same; check it and redeploy the web project |
| Browser console: *blocked by CORS policy* | `CORS_ORIGINS` on the API project doesn't exactly match the web domain (scheme, no trailing slash), or the API wasn't redeployed after changing it |
| Browser console: *violates Content Security Policy … connect-src* | The web project was built with a different API URL: fix `NEXT_PUBLIC_API_URL`, redeploy |
| `/readyz` shows `"database": false` | `DATABASE_URL` is wrong, or the Neon compute is waking up: retry |
| API answers but searches fail, or replies say the knowledge base is down | Step 2 wasn't run against this database: run `db-prepare` |
| Replies say the models are busy | Groq free-tier per-minute limits; wait for the countdown. A missing `GROQ_API_KEY` shows as `"status":"degraded"` in `/readyz` |
| API logs show `embedder_ready … source: /tmp/fastembed` | The build didn't bundle the model, so each cold start downloads it (slower, but it works). Check the build log for the `vercel build:` line |
| A push redeployed both projects | Each project builds every push by default. Optional: **Settings → Build and Deployment → Ignored Build Step** to skip builds when its root directory is unchanged |

## Doing it with the Vercel CLI instead

The live demo was set up this way (`npm i -g vercel`, `vercel login`):

```bash
cd apps/api
vercel project create support-agent-api
vercel link --yes --project support-agent-api
vercel project update support-agent-api --framework fastapi   # a CLI-created project has no preset
printf '%s' "$VALUE" | vercel env add DATABASE_URL production   # likewise for each variable
vercel deploy --prod

cd ../..                                                         # web: upload the whole workspace
vercel project update <web-project> --root-directory apps/web --framework nextjs   --source-files-outside-root-directory --node-version 24.x
vercel link --yes --project <web-project>
vercel deploy --prod
```

* Without the FastAPI preset, the build finishes in under a second and every route returns
  `NOT_FOUND`.
* `vercel link` adds `.vercel` and `.env*` to `.gitignore` and creates `.env.local`. The repo
  already ignores both. Revert the `.gitignore` edit: its `.env*` line would stop git tracking
  `.env.example`.
* On the Hobby plan, a project connected to a Git repository only builds commits authored by the
  account owner. A CLI deploy of someone else's commit fails with *"The commit author doesn't
  have access to this team"*. Deploy from the owner's commits, or `vercel git disconnect` and
  deploy with the CLI.
* Environment changes apply from the next deployment: run `vercel deploy --prod` again after
  `vercel env add`.

## Alternative: the Docker image on Render

[`render.yaml`](../render.yaml) deploys the same API as a long-running container on Render's free
plan (Render asks for a card on file). There `serve` does step 2 itself on every boot, and
`TRUSTED_PROXY_HOPS=1` also applies. Use it with **New → Blueprint**, entering `DATABASE_URL`,
`GROQ_API_KEY` and `CORS_ORIGINS` when prompted.
