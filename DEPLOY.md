# Deploy a free public demo

| Piece | Free host |
|---|---|
| Frontend (`apps/web`) | Vercel |
| API + telemetry worker (`apps/api`) | Render free web service (worker runs in-process) |
| PostgreSQL + TimescaleDB | Neon |
| Redis | Redis Cloud free database |

The free Render service sleeps after about 15 idle minutes. The first visit after that takes 30–60 seconds while it wakes up.

Generate two secrets first:

```sh
openssl rand -hex 32   # markup_app database password
openssl rand -hex 32   # PROXY_SHARED_SECRET (same value on Render and Vercel)
```

## 1. Database — Neon

1. Create a project at neon.tech. If `CREATE EXTENSION timescaledb` fails on the chosen Postgres version, recreate it on Postgres 17.
2. Open the **SQL Editor** and run the whole of [`db/001_init.sql`](db/001_init.sql).
3. Immediately replace the development password of the application role:
   ```sql
   ALTER ROLE markup_app PASSWORD '<database password from above>';
   ```
4. Build `DATABASE_URL` from the **direct (non-pooled)** host shown in Neon's connection details:
   ```
   postgresql+asyncpg://markup_app:<database password>@<ep-xxx>.<region>.aws.neon.tech/<database>?ssl=require
   ```
   You can also paste Neon's connection string as given (`postgresql://…?sslmode=require&channel_binding=require`). The API converts it to the asyncpg driver automatically. Either way, replace the user and password with `markup_app` and its password. Never use the owner role here: the app must connect as `markup_app` so row-level security applies.

## 2. Redis — Redis Cloud

Create a free database at redis.io/cloud and copy its URL: `redis://default:<password>@<host>:<port>`.

## 3. API — Render

1. In Render, choose **New → Blueprint** and select this GitHub repository. Render reads [`render.yaml`](render.yaml).
2. Fill in the prompted values:
   - `DATABASE_URL`: from step 1
   - `REDIS_URL`: from step 2
   - `WEB_ORIGIN`: `https://<your-project>.vercel.app` (a guess is fine for now; fix it after step 4)
   - `API_ORIGIN`: `https://markup-api.onrender.com` (the URL Render shows for the service)
   - `PROXY_SHARED_SECRET`: the second secret
3. After the deploy, check that `https://<api>.onrender.com/readyz` returns `{"status":"ready"}`.

## 4. Frontend — Vercel

1. In Vercel, go to **Add New → Project** and import this repository.
2. Set **Root Directory** to `apps/web`. The framework preset is detected as Next.js.
3. Add these environment variables:
   - `API_INTERNAL_URL` = `https://<api>.onrender.com`
   - `PROXY_SHARED_SECRET` = the same second secret
   - `NEXT_PUBLIC_DEMO_LOGIN` = `true`. This shows the demo email and password on the login page straight away, with a **Use demo account** button, even while the API is still waking up. It is read at build time, so redeploy after changing it.
4. Deploy. Then make sure Render's `WEB_ORIGIN` exactly matches the production URL, with no trailing slash, and redeploy the API if you changed it.

Share the **production** `*.vercel.app` URL. Sign-in on Vercel preview URLs fails, because their origin differs from `WEB_ORIGIN`.

## Notes

- **Public demo login.** Visitors sign in with `operator@markupventures.com` / `Markup-Demo-2026!`. The API accepts them only when `DEMO_LOGIN_ENABLED=true` and `PUBLIC_DEMO=true` are set on Render. The login page shows them once the API is reachable, or immediately when `NEXT_PUBLIC_DEMO_LOGIN=true` is set on Vercel. Every visitor uses the same tenant and can add or change its data. For private accounts, set both to `false` and configure `AUTH_USERS_JSON` (see README).
- **Sample data.** With `PUBLIC_DEMO=true`, the API writes a five-machine sample fleet into the database on startup. It fills in the last 24 hours of readings at 30-minute intervals, then adds a new reading every 30 minutes. When the free service wakes from sleep, it fills in the readings it missed. The rows are real database records, labelled `data_source: sample`.
- **Login rate limit.** The limit is 10 attempts per 15 minutes per visitor IP. This needs `PROXY_SHARED_SECRET` on both Render and Vercel. Without it, all visitors share one limit.
- **Live updates.** These use Server-Sent Events through the Vercel proxy, so no extra setup is needed. Leave `NEXT_PUBLIC_WS_URL` unset.
