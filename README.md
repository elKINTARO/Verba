# Verba

Internal corporate messenger with real-time AI translation. Someone writes in
their own language; every recipient reads it in theirs. Both the original and
each reader's translation are stored, so the UI can always show the source.

- **Backend** — Python 3.12, FastAPI, WebSocket + REST, async SQLAlchemy, PostgreSQL, Redis
- **Client** — React Native via Expo (iOS and web), TypeScript, Expo Router, React Query
- **Translation** — a commercial LLM API behind a swappable adapter, with a
  cheap/strong model router and a Redis cache

## Requirements

Docker with Compose. For the client and the test suites also Node 20+ and
[uv](https://docs.astral.sh/uv/).

## Running it

```bash
cp .env.example .env      # then fill it in — see Configuration below
make up                   # db, redis, backend
make migrate              # required: nothing migrates on startup
make health               # {"status":"ok","db":true,"redis":true}
```

The API is on <http://localhost:8000>, OpenAPI docs at `/docs`.

`make` with no arguments lists every target.

## Configuration

All of it lives in `.env`, which is gitignored. `.env.example` lists every key;
these are the ones without a usable default:

| Key | Notes |
|---|---|
| `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`, `REDIS_PASSWORD` | any random strings — Compose refuses to start without them |
| `JWT_SECRET` | long random string |
| `TRANSLATION_PROVIDER` | `mock` by default; set to `claude` for real translation |
| `ANTHROPIC_API_KEY` | required once the provider is `claude` |
| `SMS_PROVIDER` | `console` prints the verification code to the backend log; `twilio` actually sends it |

Never commit `.env`.

## Web client

The Expo app also builds for the browser, and the backend serves it from its own
origin — so there is no second host and no CORS to configure:

```bash
make web-deploy           # export into backend/web, then restart the backend
```

Then open <http://localhost:8000>.

## Mobile client

```bash
make mobile-install
make mobile-start         # Expo dev server; press i for the iOS simulator
```

Verba is a fresh app, so it has no Expo/EAS project and no Firebase project yet.
Before the first native build:

1. `cd mobile && npx eas-cli login`, then `npx eas-cli init` — this links the app to
   your Expo account and writes `extra.eas.projectId` into `app.json` (push
   notifications need it).
2. In the Firebase console create a project, add an **Android** app with the
   package name `com.verba.app`, download `google-services.json` and put it at
   `mobile/google-services.json`. Android builds fail without it. Then upload the
   FCM service-account key to Expo: `npx eas-cli credentials` → Android →
   Google Service Account / FCM V1.
3. iOS uses the bundle id `com.verba.app`; EAS creates the push key itself during
   the first iOS build.
4. `make build-android` (or `make build-ios`) produces an installable test build.

Release builds talk to the URL in `mobile/eas.json` (`EXPO_PUBLIC_API_URL`); set
it to your Render service URL first.

## Tests

```bash
make test                 # pytest + jest
make mobile-typecheck
```

## Deploying (free, for a demo)

`render.yaml` is a Render Blueprint for a deployment that costs nothing:

| Piece | Where | Free tier |
|---|---|---|
| API + WebSocket + translation workers + web client | Render web service `verba`, `ROLE=all` | yes, sleeps after ~15 min idle |
| Redis | Render Key Value `verba-redis` | yes, 25 MB, no persistence (only cache and queues live there) |
| Postgres | [Neon](https://neon.tech) | yes, does not expire |
| Translation | Gemini API ([AI Studio](https://aistudio.google.com) key) | yes, rate-limited |

The image builds the web client itself, so a deploy is just a push — the served
bundle reads its own origin at runtime and needs no build-time API URL.

Steps:

1. **Neon** — create a project and copy the **direct** connection string (not the
   `-pooler` one: the pooled endpoint puts PgBouncer in transaction mode, which
   breaks the prepared statements asyncpg uses). Turn it into
   `postgresql+asyncpg://USER:PASS@HOST/DB?ssl=require` — `asyncpg` wants
   `ssl=require`, not `sslmode=require`, and no `channel_binding`.
2. **Migrate it from your machine** (nothing migrates on startup, and a free plan has
   no shell):
   ```bash
   DATABASE_URL='postgresql+asyncpg://…?ssl=require' make migrate-remote
   ```
   Environment variables win over `.env`, so this does not touch your local database.
3. **Render** — push the repo to GitHub, then *New → Blueprint* and pick it. Render
   asks for the `sync: false` values: `DATABASE_URL` (from step 1) and
   `GEMINI_API_KEY`. The rest may stay empty.
4. **Sign in and become admin.** Sign-up is open (`INVITE_ONLY=false`): any number can
   sign in at the service URL, and the SMS code is printed in the service's **Logs**
   tab, since `SMS_PROVIDER=console`. Sign in once, then make your number admin:
   ```bash
   psql 'postgresql://…?sslmode=require' -v admin_phone='+380…' -f scripts/make-admin.sql
   ```
   (`psql` wants the plain `postgresql://` URL.) With sign-up open the "people" part
   of the admin panel is hidden on purpose; costs, reports and appointing further
   admins by number still work. Set `INVITE_ONLY=true` to go back to an allow-list.
5. Put the service URL (e.g. `https://verba.onrender.com` — Render adds a suffix if
   the name is taken) into `mobile/eas.json` before building the mobile app.

Things to know:

- **`ENVIRONMENT=demo`** relaxes the production guard on purpose: console SMS, one
  database role, wildcard CORS. Fine for coursework, not for real users.
- **`DEMO_VERIFICATION_CODE`** (six digits) makes every allowed number accept that
  code — convenient at the defence, but anyone who knows an allowed number can sign
  in as that person. Clear it afterwards.
- **The free service sleeps after ~15 minutes idle.** The cold start takes 30–60 s
  and open WebSockets drop. Before a demo, open the site a few minutes early, or
  have a free pinger (cron-job.org, UptimeRobot) hit `/health` every 10 minutes.
  One always-awake service fits in Render's 750 free hours a month.
- **Attachments, voice messages and documents are off** unless you set
  `STORAGE_PROVIDER=r2` and the `R2_*` keys (Cloudflare R2 has a free tier but asks
  for a card). Text chat and translation work without it.
- **Redis must be priced per instance, not per command.** The workers hold the queue
  open with a blocking pop — roughly 80k commands a day with nobody connected — so a
  per-command free tier such as Upstash's 10k/day does not fit. Render's Key Value does.
- Render's own free Postgres is deliberately not used: it is deleted after about a
  month.

## Layout

```
backend/app/api           routers — REST and WebSocket
backend/app/services      business logic; translation/ is the critical path
backend/app/models        one SQLAlchemy model per file
backend/alembic           migrations
mobile/app                Expo Router screens
mobile/services           API and WebSocket clients
scripts/backup-db.sh      pg_dump into ~/verba-backups, meant for cron
```

## Before changing anything

- **Translation is asynchronous.** The sender is acked immediately and the
  translation arrives later over the WebSocket. Nothing in the UI waits on it.
- **No provider SDK is imported outside `services/translation/providers/`.**
  Swapping providers must not touch anything else.
- **Reading language is per user.** Translation style is per chat member and
  shapes that member's *outgoing* messages, not what they receive.
- **A backup is only real once you have restored it.** `scripts/backup-db.sh`
  documents the restore command in its header.
