# Hotel PMS

A Django-based property management system for hotels and similar properties. It covers front desk operations (reservations, stays, guests, room board), inventory and maintenance, finance (day close, cash, expenses, P&L), stock, analytics, and reporting—with role-based access per property.

Default timezone is **Asia/Dhaka**.

## Tech stack

- **Python 3.13** · **Django 6.1**
- **Daphne** (ASGI) for production HTTP
- **PostgreSQL** in Docker production; **SQLite** for local development when `POSTGRES_HOST` is unset
- **Nginx** reverse proxy in the production Compose stack

## Features

| Area | Modules |
|------|---------|
| Front desk | Dashboard, reservation grid, stay view, guest profiles, room board, rooms |
| Operations | Maintenance tickets |
| Finance | Day close, cash drawer, expenses, profit & loss |
| Stores | Items, purchases, suppliers, room amenities, stock history |
| Insights | Analytics, reports |
| System | Administration (users, roles, settings), Django admin |

## Requirements

- Python 3.13+
- [Optional] Docker and Docker Compose for production deployment

## Local development

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/). Without `POSTGRES_HOST`, the app uses `db.sqlite3` in the project root.

### Demo data

Load a sample property (rooms, bookings, demo admin user):

```bash
python manage.py load_demo
```

Sign in with **farhana.kabir@hotelshapla.com.bd** / **changeme** (change the password after first login).

### Static files (optional)

For production-like static serving locally:

```bash
python manage.py collectstatic --noinput
```

### Tests

```bash
python manage.py test
```

## Production (Docker)

1. Copy environment defaults and edit secrets:

   ```bash
   cp .env.example .env
   ```

2. Set at least `POSTGRES_PASSWORD` and `DJANGO_SECRET_KEY` in `.env`. Adjust `HTTP_PORT`, `DJANGO_ALLOWED_HOSTS`, and `DJANGO_CSRF_TRUSTED_ORIGINS` for your domain.

3. Start the stack:

   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```

   Services: **PostgreSQL**, **web** (migrations, `collectstatic`, Daphne on port 8000 inside the network), and **nginx** on `${HTTP_PORT:-80}`.

4. Create an admin user (first deploy):

   ```bash
   docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser
   ```

## Environment variables

See [`.env.example`](.env.example):

| Variable | Purpose |
|----------|---------|
| `HTTP_PORT` | Host port for nginx |
| `DJANGO_SECRET_KEY` | Django secret key |
| `DJANGO_DEBUG` | `1` / `0` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated origins (scheme + host) |
| `POSTGRES_*` | Database connection (set `POSTGRES_HOST` to enable PostgreSQL) |

## Project layout

```
config/          Django settings, URLs, ASGI/WSGI
apps/            Domain apps (accounts, properties, inventory, reservations, …)
templates/       Shared HTML templates
docker/          Nginx config and container entrypoint
```

App-specific notes: [`apps/finance/README.md`](apps/finance/README.md), [`apps/analytics/README.md`](apps/analytics/README.md).

## License

Proprietary unless otherwise noted in the repository.