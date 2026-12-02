# BRANCHIN

A monorepo for the Branchin platform. The current focus is the **control-plane**, a Django + Django REST Framework service that owns identity, accounts, and reliable email-delivery orchestration.

> Status: early development. The control-plane currently implements user registration and the foundations for email verification and asynchronous event delivery.

## Repository Layout

```
.
├── apps/
│   └── control-plane/        # Django backend service (active)
├── infra/                    # Infrastructure-as-code (placeholder)
├── packages/                 # Shared packages (placeholder)
├── scripts/                  # Developer/automation scripts (placeholder)
├── tests/                    # Cross-service tests (placeholder)
├── CONTRIBUTING.md
└── README.md
```

## Control Plane

The control plane is a Django project organized into a small set of focused apps.

```
apps/control-plane/
├── manage.py
├── config/
│   ├── settings/
│   │   ├── base.py           # Shared configuration
│   │   ├── development.py    # Local PostgreSQL + DEBUG
│   │   └── testing.py        # Isolated test configuration
│   ├── urls.py               # Root URL configuration
│   ├── asgi.py
│   └── wsgi.py
└── apps/
    ├── accounts/             # Custom user, registration, email verification
    └── core/                 # Outbox events, email delivery, encryption
```

### Features

- **Custom user model** (`accounts.User`)
  - UUID primary key, email-based authentication (`USERNAME_FIELD = "email"`).
  - Case-insensitive unique email (normalized on save + DB constraint).
  - Custom `UserManager` supporting `create_user` / `create_superuser`.
  - Extended admin integration.

- **Registration API** — `POST /auth/register`
  - Validates email, password strength (Django validators), and full name.
  - Returns `id`, `email`, `is_verified`, and `created_at` (never the password).
  - Duplicate emails are rejected (`400`, or `409` on a concurrent-insert race).

- **Email verification foundation**
  - Generates a cryptographically secure raw token (`secrets.token_urlsafe`).
  - Stores only a **SHA-256 hash** in `accounts.EmailVerificationToken` (30-minute expiry).
  - Provides `verify_email_token()` with row locking, expiry/usage checks, and idempotent verification.

- **Reliable email delivery**
  - Raw verification tokens are **encrypted at rest** with Fernet (`core.encryption`).
  - `core.EmailDelivery` tracks status (`pending`/`sent`/`failed`/`expired`), attempts, and expiry.
  - A **transactional outbox** (`core.OutboxEvent`) records `identity.email_verification.requested` events for later async publication.

- **Transactional registration flow**
  - `register_user()` runs inside `transaction.atomic()`, creating the user, verification token, encrypted delivery record, and outbox event atomically.
  - Any failure (e.g. encryption) rolls the entire registration back.

## Requirements

- Python 3.14+
- PostgreSQL 14+ (development)
- Dependencies:
  - `Django==6.1.3`
  - `djangorestframework==3.18.3`
  - `psycopg==3.3.9` (PostgreSQL driver)
  - `cryptography==50.0.2`
  - `python-dotenv==1.2.4`
  - `pytest-django==4.14.0` (optional test runner)

## Getting Started

### 1. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```powershell
pip install "Django==6.1.3" "djangorestframework==3.18.3" "psycopg[binary]==3.3.9" "cryptography==50.0.2" "python-dotenv==1.2.4" "pytest-django==4.14.0"
```


### 3. Set up the database

Ensure PostgreSQL is running and the database/user exist, then:

```powershell
python apps/control-plane/manage.py migrate
python apps/control-plane/manage.py createsuperuser
```

### 4. Run the server

```powershell
python apps/control-plane/manage.py runserver
```

- API: `http://127.0.0.1:8000/auth/register`
- Admin: `http://127.0.0.1:8000/admin/`

## API

### `POST /auth/register`

Register a new account.

**Request**

```json
{
  "email": "developer@example.com",
  "password": "A-Strong-Password-123!",
  "full_name": "Test Developer"
}
```

**Response — `201 Created`**

```json
{
  "id": "6f1b2c3d-...",
  "email": "developer@example.com",
  "is_verified": false,
  "created_at": "2026-01-01T00:00:00Z"
}
```

**Errors**

| Status | Condition |
| --- | --- |
| `400 Bad Request` | Invalid email, weak/short password, empty full name, or duplicate email |
| `409 Conflict` | Duplicate email created concurrently |

## Settings

The project uses a layered settings package:

- `config.settings.base` — shared configuration, defaults to SQLite and the console email backend.
- `config.settings.development` — local PostgreSQL, `DEBUG=True`. **Default for `manage.py`.**
- `config.settings.testing` — isolated, `DEBUG=False`.

Select a settings module with `DJANGO_SETTINGS_MODULE`.

## Testing

Tests live in `apps/control-plane/apps/accounts/tests.py` and cover the user model, registration API, token hashing/encryption, and transaction rollback behavior.

Using Django's test runner:

```powershell
python apps/control-plane/manage.py test apps.accounts
```

Using pytest-django:

```powershell
pytest apps/control-plane
```

## Roadmap

- Email verification endpoint (service layer already implemented).
- Outbox publisher / worker to dispatch `identity.email_verification.requested` events.
- Real email delivery backend (replacing the console backend).
- Additional control-plane domains and shared packages under `packages/`.
- Infrastructure and deployment automation under `infra/`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security Notes

- `.env` is gitignored — never commit secrets or keys.
- Only SHA-256 token hashes are persisted; raw tokens are encrypted at rest.
- Registration logic deliberately keeps email delivery and event publication outside the request/transaction path via the outbox pattern.
