# LedgerDesk — Customer Support Ticket System

A customer support ticket system built with **Python, Flask, PostgreSQL (Neon), HTML, CSS, and vanilla JavaScript** (no frontend frameworks).

Every table in the database holds **exactly 5 attributes** across **7 normalized tables** (35 columns total, 3NF/BCNF).

## Project Structure

```text
.
├── .env.example                 # Environment variable template
├── .gitignore                   # Git ignore rules
├── README.md                    # Setup and deployment guide
├── render.yaml                  # Render web service blueprint
├── requirements.txt             # Python dependencies
├── run.py                       # WSGI entry point (gunicorn / local dev)
├── sql/
│   ├── schema.sql               # DDL for all 7 tables, constraints, and indexes
│   ├── seed.sql                 # Realistic sample data with salted password hashes
│   └── verify.sql               # Row counts, FK checks, negative FK tests, joins
├── diagrams/
│   ├── logical_er_diagram.{svg,png,pdf}
│   └── physical_schema_diagram.{svg,png,pdf}
└── app/
    ├── __init__.py              # Flask app factory, CSRF, security headers, errors
    ├── config.py                # Environment-driven configuration (no secrets in code)
    ├── db.py                    # PostgreSQL connection pool and transaction helpers
    ├── auth_utils.py            # Session loader and role-based access decorators
    ├── sla.py                   # SLA duration and status evaluation
    ├── queries.py               # 6 predefined parameterized SQL query runners
    ├── routes/
    │   ├── auth.py              # /login, /register, /logout
    │   ├── customer.py          # /tickets, /tickets/new
    │   ├── tickets.py           # /tickets/<id>, assign, status, resolve
    │   ├── agent.py             # /agent/queue, availability toggle
    │   ├── admin.py             # /admin/overview
    │   └── reference.py         # /diagrams (+ export downloads), /sql-queries
    ├── templates/               # Jinja2 HTML templates + monochrome inline SVG icons
    └── static/
        ├── css/style.css        # Charcoal dark editorial design system
        └── js/app.js            # Vanilla JS interactions (drawer, zoom, auto-priority)
```

## Database Overview (7 Tables × 5 Attributes)

| Table | Primary Key | Foreign Keys (`ON DELETE`) | Purpose |
|---|---|---|---|
| `users` | `user_id` | — | Authentication, display name, and role (`customer`, `agent`, `admin`) |
| `agents` | `agent_id` | `user_id -> users` (`CASCADE`) | Optional 1:1 staff profile with department, cap, and availability |
| `priorities` | `priority_id` | — | Severity rank (1–5) and SLA response/resolution targets |
| `categories` | `category_id` | `default_priority_id -> priorities` (`RESTRICT`) | Issue catalog with suggested priority and soft-retire flag |
| `tickets` | `ticket_id` | `customer_id -> users` (`RESTRICT`), `agent_id -> agents` (`SET NULL`) | Routing header, workflow status, and SLA creation timestamp |
| `ticket_details` | `ticket_id` | `ticket_id -> tickets` (`CASCADE`), `category_id` & `priority_id` (`RESTRICT`) | Identifying 1:1 ticket payload (`subject`, `description`) |
| `resolutions` | `resolution_id` | `ticket_id -> tickets` (`CASCADE`), `agent_id -> agents` (`RESTRICT`) | Optional 1:1 closure summary authored by an agent |

## Seeded Demo Accounts

All passwords in `sql/seed.sql` are stored as individually salted `pbkdf2:sha256` hashes.

| Role | Name | Email | Password |
|---|---|---|---|
| `admin` | Aditya Kumar | `admin@ledgerdesk.example` | `AdminPass!2026` |
| `agent` | Priya Sharma | `priya.sharma@ledgerdesk.example` | `AgentPass!2026` |
| `agent` | Arjun Verma | `arjun.verma@ledgerdesk.example` | `AgentPass!2026` |
| `agent` | Elena Rostova | `elena.rostova@ledgerdesk.example` | `AgentPass!2026` |
| `agent` | Daniel Okafor | `daniel.okafor@ledgerdesk.example` | `AgentPass!2026` |
| `customer` | Aarav Mehta | `aarav.mehta@example.com` | `CustomerPass!2026` |
| `customer` | Claire Bennett | `claire.bennett@example.com` | `CustomerPass!2026` |

New customers can also register at `/register`.

## Security Highlights

- **Parameterized SQL only:** Every query binds values via `psycopg` `%s` placeholders.
- **No free-text SQL execution:** `/sql-queries` executes only 6 predefined statements (`CREATE`, `INSERT`, `SELECT`, `UPDATE`, `DELETE`, `JOIN`). All write demos run inside `BEGIN ... ROLLBACK`.
- **CSRF protection:** `Flask-WTF` validates CSRF tokens on every `POST` route.
- **Password hashing & sessions:** Salted `pbkdf2:sha256` hashes (`260,000` iterations), `HttpOnly` signed session cookies, configurable `Secure` and `SameSite` flags, and role decorators enforcing customer ownership on `/tickets/<id>`.
- **Environment secrets:** `SECRET_KEY` and `DATABASE_URL` are required environment variables; nothing is hardcoded.

## Local Setup

1. Create a virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Create `.env` from `.env.example`:
   ```bash
   cp .env.example .env
   ```
   Fill in `DATABASE_URL` (local PostgreSQL or Neon) and generate `SECRET_KEY`:
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```

3. Initialize, seed, and verify the database:
   ```bash
   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/schema.sql
   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/seed.sql
   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/verify.sql
   ```

4. Run the application:
   ```bash
   python3 run.py
   ```
   Open `http://localhost:5000`.

## Deploying to Neon + Render

**Why not Vercel?** Flask renders the vanilla HTML/CSS/JS templates directly as a persistent WSGI application (`gunicorn`), which fits Render natively with connection pooling and session cookies. Splitting static files onto Vercel adds CORS and cross-site cookie friction without meaningful gain.

### 1. Set up PostgreSQL on Neon
1. Create a project at [neon.tech](https://neon.tech) using PostgreSQL 17.
2. In **Connection Details**, toggle **Connection pooling** on (the hostname contains `-pooler`) and copy the connection string ending in `?sslmode=require`.
3. Load the schema and seed data from your terminal (or paste `sql/schema.sql` then `sql/seed.sql` into the **Neon SQL Editor**):
   ```bash
   psql "YOUR_NEON_POOLED_URL" -v ON_ERROR_STOP=1 -f sql/schema.sql
   psql "YOUR_NEON_POOLED_URL" -v ON_ERROR_STOP=1 -f sql/seed.sql
   psql "YOUR_NEON_POOLED_URL" -v ON_ERROR_STOP=1 -f sql/verify.sql
   ```

### 2. Deploy Flask on Render
1. Push this repository to GitHub or GitLab (ensure `.env` is not committed).
2. In the [Render Dashboard](https://dashboard.render.com), choose **New → Web Service** (or **New → Blueprint** to pick up `render.yaml` automatically).
3. Configure:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn run:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`
4. Add environment variables in Render:
   - `DATABASE_URL` — your Neon **pooled** connection string (`?sslmode=require`)
   - `SECRET_KEY` — click **Generate** (or paste a 64-character hex string)
   - `SESSION_COOKIE_SECURE` — `true`
   - `SESSION_COOKIE_SAMESITE` — `Lax`
   - `FLASK_DEBUG` — `false`
5. Deploy and open the generated `https://*.onrender.com` URL. Visit `/diagrams` and `/sql-queries` to verify live database connectivity.
