# Deployment guide (Cloudflare frontend + Hetzner backend)

How LifeOS is hosted in production, and how to reproduce or update it.
Written for the next time you touch this — no step assumes you remember
the previous session.

## Mental model

Four homes, each does one job:

| Piece    | Where it lives                          | What it does |
| -------- | --------------------------------------- | ------------ |
| Frontend | Cloudflare (Workers static assets)      | Serves the built React app at `life.mirzairis.dev` |
| Backend  | Hetzner VPS (Docker containers)         | FastAPI + scheduler behind Caddy at `api.mirzairis.dev` |
| Database | Supabase (unchanged from local dev)     | All data; the VPS only holds code + config |
| Phone    | MacroDroid                              | POSTs SMS text to `https://api.mirzairis.dev/api/webhooks/sms` |

The browser calls the API cross-origin:
`life.mirzairis.dev` (frontend) → `api.mirzairis.dev` (backend), always
HTTPS. That is why the domain exists: a public HTTPS page cannot call a
plain-HTTP API (mixed content), and MacroDroid needs a stable public
URL that works outside the home Wi-Fi.

Key terms, once:

- **SSH** — your laptop terminal driving the server's terminal.
  `ssh root@SERVER_IP` = log in as root with your SSH key.
- **Docker image / container** — the backend packaged once (Python 3.12
  + dependencies + code); containers are running instances of it.
- **Reverse proxy (Caddy)** — the only thing listening on ports 80/443.
  It terminates HTTPS and forwards to the API container on the private
  Docker network. Port 8000 is never published on the host.
- **Scheduler** — a second container running `python -m app.scheduler`,
  the same due-jobs loop. Exactly one instance must run; the API
  container forces its own in-app scheduler off.

## Prerequisites

- Repo pushed to GitHub (`main` is the deploy branch).
- Cloudflare account owning the domain zone (registrar + DNS in one).
- Hetzner Cloud server (Ubuntu 24.04+), SSH key added at creation.
- Supabase project: migrations at head, one Auth user created
  (sign-up disabled), local `backend/.env` ready to copy.

## 1. DNS records (Cloudflare zone)

In **Domains → your domain → DNS → Records**:

| Name  | Type | Content        | Proxy status | Why |
| ----- | ---- | -------------- | ------------ | --- |
| `@`   | Worker (portfolio) | existing | Proxied | Portfolio site; untouched by this deployment |
| `life` | Worker (`lifeos`) | created via Custom Domain in step 2 | Proxied | LifeOS frontend |
| `api` | A | `YOUR_SERVER_IPV4` | **DNS only** (grey cloud) | Backend origin; DNS-only so Caddy can pass the Let's Encrypt HTTP-01 challenge directly |
| `www` | — | none yet | — | Optional redirect to the root; not required |

Only the `api` A record is added by hand. The `life` record is created
automatically when the custom domain is attached in step 2.

## 2. Frontend on Cloudflare (Workers Builds)

1. **Workers & Pages → Create → Import repository** → select this repo.
2. Fill in exactly:
   - Project name: `lifeos`
   - **Path:** `/frontend`
   - Build command: `npm run build`
   - Deploy command: `npx wrangler deploy`
   - Preview command: `npx wrangler preview`
3. API token: the dropdown holds your Cloudflare API tokens. Reusing an
   existing build token is fine if it may deploy Workers; if the deploy
   fails with 401/403, create a token with Workers Scripts edit and
   select it. Never paste token values into git or chat.
4. Environment variables (**before** first deploy — Vite bakes them into
   the bundle at build time):

   | Variable | Value |
   | -------- | ----- |
   | `NODE_VERSION` | `22` |
   | `VITE_API_URL` | `https://api.mirzairis.dev` |
   | `VITE_SUPABASE_URL` | same as local `frontend/.env` |
   | `VITE_SUPABASE_ANON_KEY` | same as local (publishable key, safe in the bundle) |
   | `VITE_USE_MOCKS` | `false` |

5. **Deploy.** Success gives you a `*.workers.dev` URL.
6. Attach the domain: project → **Domains → Add Domain** → pick the
   zone → subdomain `life`. Cloudflare creates the DNS record and the
   HTTPS certificate for `life.mirzairis.dev` automatically.

SPA routing is handled by `frontend/wrangler.jsonc`
(`assets.not_found_handling: "single-page-application"`). Do **not**
add a `public/_redirects` catch-all — together with the config above
Cloudflare rejects it as an infinite redirect loop.

## 3. Server preparation (Hetzner, via SSH)

```bash
ssh root@YOUR_SERVER_IPV4
apt-get update
apt-get install -y ca-certificates curl git ufw
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
docker --version
docker compose version
```

Firewall — allow first, enable second, always in this order:

```bash
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable
ufw status
```

Expected: active, with 22/80/443 ALLOW IN (v4+v6), default deny incoming.

## 4. Clone + server env

On the server:

```bash
mkdir -p /opt/lifeos
git clone https://github.com/Iris94/LifeOS.git /opt/lifeos/repo
```

From your laptop (repo root) — copies the real `.env` machine-to-machine
over SSH; the file never passes through git, chat or email:

```bash
scp backend/.env root@YOUR_SERVER_IPV4:/opt/lifeos/repo/backend/.env
```

Back on the server, set the three production values (all other keys —
`DATABASE_URL`, `FERNET_KEY`, `SMS_WEBHOOK_KEY`, `SUPABASE_URL` — stay
exactly as copied; `FERNET_KEY` must match local dev or provider keys
in the DB cannot be decrypted):

```bash
cd /opt/lifeos/repo
python3 - <<'PY'
import re, pathlib
p = pathlib.Path("backend/.env")
text = p.read_text()
def set_key(k, v):
    global text
    if re.search(rf"^{k}=.*$", text, re.M):
        text = re.sub(rf"^{k}=.*$", f"{k}={v}", text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + f"\n{k}={v}\n"
set_key("APP_ENV", "production")
set_key("AUTH_REQUIRED", "true")
set_key("CORS_ORIGINS", "https://life.mirzairis.dev")
p.write_text(text)
PY
chmod 600 backend/.env
```

Every non-comment line in `.env` must be `KEY=value` — Docker Compose
rejects stray fragments that the local dotenv parser tolerates.

## 5. Deploy the backend

On the server, from `/opt/lifeos/repo`:

```bash
docker compose -f docker-compose.prod.yml run --rm migrate
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
```

- `migrate` builds the image once and runs `alembic upgrade head`
  against the shared Supabase database (a no-op when already at head).
- `up -d` starts `api` (healthy), `scheduler`, and `caddy`.
- The first Caddy start obtains the Let's Encrypt certificate for
  `api.<domain>` automatically (needs the DNS-only A record from
  step 1 and ports 80/443 open).

## 6. Verify

```bash
curl -s https://api.mirzairis.dev/health
# {"status":"ok"}

curl -s -w "\n%{http_code}\n" https://api.mirzairis.dev/api/domains
# {"detail":"Missing access token"} / 401 — auth gate is on

curl -s -o /dev/null -w "%{http_code}\n" https://life.mirzairis.dev/
# 200
```

Then open `https://life.mirzairis.dev` and sign in. Dashboard data
loading means frontend → backend → Supabase all talk.

## 7. MacroDroid (phone)

In the SMS macro's HTTP action change only the URL:

```text
https://api.mirzairis.dev/api/webhooks/sms
```

Header (`X-API-Key`), JSON body (`{sms_number}` / `{sms_message}`
tokens) and the ProCredit trigger stay exactly as they are. After the
change the laptop no longer needs to be powered for any of this.

## Day-2 operations

Update after pushing to `main` — on the server:

```bash
cd /opt/lifeos/repo
git pull
docker compose -f docker-compose.prod.yml run --rm migrate
docker compose -f docker-compose.prod.yml up -d --build
```

Frontend updates need no server work: the Cloudflare Git build
redeploys itself on every push to `main`.

```bash
docker compose -f docker-compose.prod.yml ps          # status
docker compose -f docker-compose.prod.yml logs -f api # follow API logs
docker compose -f docker-compose.prod.yml logs --tail=100 caddy scheduler
docker compose -f docker-compose.prod.yml restart api # restart one service
```

Rollback: on the server, `git checkout <known-good-commit>`, re-run
migrate only if the older code expects an older schema (prefer
forward-only migrations; check `alembic downgrade` support before
using it), then `up -d --build`. State that matters lives in Supabase,
not in the containers; the only server-local state is Caddy's
certificate volume (`caddy_data`).

## Troubleshooting

| Symptom | Check first |
| ------- | ----------- |
| Certificate never appears | `api` record is **DNS only**, resolves to this server, ports 80/443 open (`ufw status`, Caddy logs) |
| 502 from Caddy | `docker compose ps` — is `api` healthy? Read `logs api` |
| Browser CORS errors | `CORS_ORIGINS` contains the exact frontend origin (`https://life.mirzairis.dev`, no trailing slash) |
| API 401 everywhere in the app | Sign-in token missing/expired, or `AUTH_REQUIRED` on while the frontend has no Supabase env — frontend env changes require a **redeploy** (Vite bakes them in) |
| SMS webhook 401 | `X-API-Key` in MacroDroid differs from server `SMS_WEBHOOK_KEY` |
| SMS webhook 503 | `SMS_WEBHOOK_KEY` empty in the server `.env` |
| Compose: "unexpected character in variable name" | A non-comment `.env` line without `=`; remove it |
| App imports fine locally, crashes in Docker | Python version gap (local 3.14 defers annotation eval, image is 3.12) — reproduce with `docker build` + container import, as with the `ClarificationContext` ordering bug |
| Duplicate jobs running | API container must have `SCHEDULER_ENABLED=false`; only the scheduler container runs the loop (compose forces both) |

## Security notes

- `backend/.env` exists only on your laptops and the server
  (`chmod 600`); never commit, paste into chat, or email it.
- The Cloudflare build token should be scoped to deploy only what's
  needed; rotate it if it ever leaks.
- SSH is key-only and root has no password on a key-provisioned
  Hetzner image; the host firewall defaults to deny-incoming.
- The API is public but authenticated: every route except `/health`
  and the key-protected SMS webhook requires your Supabase token.
