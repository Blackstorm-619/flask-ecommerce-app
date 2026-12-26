# AP Market

A small shop where every item exists exactly once. When you buy a print it
leaves the shop floor and hangs on your line. It stays yours until you relist
it, and then it goes back on sale.

The backend is Flask with a JSON API, Razorpay checkout and a mock payment mode
for local work. There are two frontends over the same database: a React +
TypeScript single-page app with a "Darkroom" design, and the original
server-rendered Jinja pages.

## Screenshots

<!--
  Placeholder: drop screenshots into docs/screenshots/ and uncomment the lines below.
  Suggested captures (1440×900, demo account signed in):
    storefront.png      the shop floor, with one sold tray showing its brass plaque
    product-drawer.png  an item drawer open, with its print, price and reviews
    drying-line.png     "Your line" with two or three bought prints and their Relist buttons
-->

| Storefront | Product drawer | Drying line |
| --- | --- | --- |
| _coming soon_ | _coming soon_ | _coming soon_ |

<!--
![The shop floor](docs/screenshots/storefront.png)
![An item drawer](docs/screenshots/product-drawer.png)
![Your line, with Relist](docs/screenshots/drying-line.png)
-->

## Quick start

You need Python 3.11 and Node 22. These commands run everything locally with
mock payments, so no Razorpay account is needed:

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                  # development + PAYMENT_MODE=mock
flask db upgrade && flask seed --demo                 # schema, 15 items, demo account
flask run & (cd frontend && cp .env.example .env.local && npm ci && npm run dev)
```

Open <http://localhost:5173> and choose **Use demo account** (`demo` /
`darkroom-demo`). The Vite dev server proxies `/api` to Flask on port 5000, so
cookies and CSRF work as same-origin. The Jinja pages are still served by
Flask at <http://localhost:5000>.

In mock mode, checkout opens a test payment window instead of Razorpay. No
money moves, but every server-side step below still runs.

### Checks

```bash
ruff check market tests && ruff format --check market tests
mypy
pytest --cov=market
bash scripts/smoke.sh                       # real server + throwaway DB: seed → login → cart → checkout → relist
(cd frontend && npm run typecheck && npm run build)
```

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the same checks
on every pull request and on pushes to `main`.

## Configuration

Flask reads its settings from environment variables, and from `.env` through
python-dotenv. `APP_ENV` chooses the config class. Each class checks its
settings at startup and refuses to start if anything required is missing or
unsafe.

| Variable | Required | Default | Notes |
| --- | --- | --- | --- |
| `APP_ENV` | no | `production` | `development`, `testing` or `production`. An unset value means production, so a forgotten setting never runs debug mode. |
| `SECRET_KEY` | yes (prod) | none | Signs sessions and CSRF tokens. Production needs at least 32 random characters: `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `DATABASE_URI` | yes (prod) | `sqlite:///market.db` in development | Any SQLAlchemy URL. A relative SQLite path is created in `instance/`. |
| `PAYMENT_MODE` | no | `razorpay` | `razorpay` or `mock`. `mock` is accepted only in development and testing; **production refuses to start with it**. |
| `RAZORPAY_KEY_ID` | when `razorpay` | none | Use test keys (`rzp_test_…`) from the Razorpay dashboard while developing. |
| `RAZORPAY_KEY_SECRET` | when `razorpay` | none | Used to create orders and to check payment signatures. Never sent to the browser. |

The test suite reads only `TEST_`-prefixed variables (`TEST_DATABASE_URI` and
so on). It defaults to in-memory SQLite and mock payments, so a developer's
`.env` can never point the tests at a real database.

The frontend's `frontend/.env.local` takes three settings:

| Variable | Default | Notes |
| --- | --- | --- |
| `API_TARGET` | `http://127.0.0.1:5000` | Where the Vite dev server proxies `/api`. |
| `VITE_DEMO_USERNAME` / `VITE_DEMO_PASSWORD` | unset | When set, the sign-in dialog shows a **Use demo account** button. Use these for local demos only. |

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        SPA["React + TypeScript SPA<br/>(frontend/, Vite)"]
        Jinja["Jinja pages<br/>(server-rendered)"]
    end

    subgraph Flask["Flask app — market.create_app()"]
        API["api blueprint<br/>/api/v1 (JSON)"]
        Main["main blueprint<br/>HTML routes"]
        Rules["cart.py · checkout.py<br/>shared business rules"]
        Pay["payments.py<br/>RazorpayGateway or MockGateway"]
    end

    DB[("SQLAlchemy database<br/>SQLite / Postgres")]
    RZP["Razorpay<br/>Orders + Checkout"]

    SPA -- "fetch + session cookie + X-CSRFToken" --> API
    Jinja -- "forms + CSRF token" --> Main
    API --> Rules
    Main --> Rules
    Rules --> DB
    Rules --> Pay
    Pay -- "create order (razorpay mode)" --> RZP
    SPA -. "Checkout widget" .-> RZP
```

- **One set of rules, two frontends.** Both blueprints call the same functions
  in `market/cart.py` and `market/checkout.py`. For example, adding to the cart,
  pruning sold items and relisting behave the same on both.
- **Money is decided on the server.** The amount charged comes from the
  database when checkout starts, never from the browser. The wallet balance on
  a user is display-only; Razorpay takes the real payment.
- **Unique items.** An item has one `owner` or none. Purchases and relists are
  single conditional `UPDATE … WHERE` statements, so two buyers or a double
  click can't both win.

The API's endpoints are listed at the top of [market/api.py](market/api.py).

## Checkout

```mermaid
sequenceDiagram
    autonumber
    actor Buyer
    participant SPA as SPA (browser)
    participant API as Flask /api/v1
    participant DB as Database
    participant GW as Gateway (Razorpay or mock)

    Buyer->>SPA: Pay ₹X
    SPA->>API: POST /checkout/order
    API->>DB: read cart, price each available item
    API->>GW: create order for the server-computed amount
    GW-->>API: order_id
    API->>DB: save PaymentIntent (status=created, items snapshot, amount)
    API-->>SPA: order_id, amount, key (or mock_payment)

    SPA->>GW: open Razorpay Checkout (or the mock payment window)
    GW-->>SPA: payment_id + signature

    SPA->>API: POST /checkout/verify {order_id, payment_id, signature}
    API->>API: check HMAC signature with the key secret
    API->>DB: UPDATE intent SET status=paid WHERE status=created
    loop each item in the snapshot
        API->>DB: UPDATE item SET owner=buyer WHERE owner IS NULL
        alt claimed
            API->>DB: insert Order, drop cart entry
        else sold to someone else first
            API->>API: log "REFUND NEEDED" (handled manually)
        end
    end
    API-->>SPA: purchased[], unavailable[]
    SPA->>Buyer: receipt, and the prints move to "Your line"
```

Verification is idempotent. Repeating it for an order that is already paid
returns the same result and never charges or transfers twice. If the browser
can't confirm a payment (network error, 5xx, session expired), the SPA keeps
the confirmation in session storage. It shows **Retry confirming payment**
instead of a new Pay button, so a buyer can't pay twice for one cart.

## Data model

```mermaid
erDiagram
    USER ||--o{ ITEM : "owns (0..1 owner)"
    USER ||--o{ CART : "has"
    USER ||--o{ ORDER : "placed"
    USER ||--o{ REVIEW : "wrote"
    USER ||--o{ PAYMENT_INTENT : "started"
    ITEM ||--o{ CART : "in"
    ITEM ||--o{ ORDER : "sold in"
    ITEM ||--o{ REVIEW : "has"
    ITEM ||--o{ PRODUCT_IMAGE : "has"
    PAYMENT_INTENT ||--o{ ORDER : "fulfilled as"

    USER {
        int id PK
        string username UK
        string email_address UK
        string password_hash "bcrypt"
        int budget "display-only wallet"
    }
    ITEM {
        int id PK
        string name UK
        int price "INR"
        string barcode UK
        string description
        int owner FK "NULL = for sale"
    }
    CART {
        int id PK
        int user_id FK
        int item_id FK
    }
    ORDER {
        int id PK
        int user_id FK
        int item_id FK
        int total_price
        string status
        datetime date_ordered
        int payment_intent_id FK
    }
    REVIEW {
        int id PK
        int user_id FK
        int item_id FK
        int rating "1-5"
        string comment
        datetime date_posted
    }
    PAYMENT_INTENT {
        int id PK
        int user_id FK
        string provider
        string provider_order_id UK
        string provider_payment_id UK
        int amount_paise
        string currency
        json items_snapshot
        string status "created → paid"
        datetime created_at
        datetime paid_at
    }
    PRODUCT_IMAGE {
        int id PK
        int item_id FK
        string image_url
    }
```

`CART` and `REVIEW` are each unique on `(user_id, item_id)`. You can review an
item if you own it or have an order for it, so relisting doesn't take that
right away.

## Database migrations

The schema is managed with Flask-Migrate (Alembic), in `migrations/`.

```bash
flask db upgrade                     # create or update the schema
flask db migrate -m "describe change" # after editing market/models.py; review the generated file
```

**Upgrading a database made by an older version of this app.** Databases from
before migrations existed were created with `db.create_all()` and have no
Alembic version table. Their schema matches the first migration, so mark them
as being at that revision and then upgrade:

```bash
flask db stamp f5f577cf937d          # 0001_initial_schema: the legacy layout
flask db upgrade                     # applies 0002 (unique items, de-duplication) and 0003 (payment intents)
```

Don't run `flask db stamp head` on such a database. It would skip the 0002 and
0003 migrations, leaving out their data clean-up and the payment tables. Back
up the file first either way.

## Deploying

- Set `APP_ENV=production`, a strong `SECRET_KEY`, `DATABASE_URI` and the
  Razorpay keys. Production refuses mock payments and sets secure cookies.
- Run `flask db upgrade` and then `flask seed`. **Don't** run `seed --demo`;
  production refuses it.
- Serve the app with a WSGI server, for example `gunicorn "market:create_app()"`.
- Build the SPA with `cd frontend && npm ci && npm run build`. Serve
  `frontend/dist/` from the same origin as Flask, for example with a reverse
  proxy that sends `/api` to gunicorn, so the session cookie and CSRF header
  work.
- `GET /api/v1/health` returns 200 when the app and database are up and 503
  when the database is not.
- Payments taken for items someone else bought first are logged as
  `REFUND NEEDED`. Watch the logs for this message and refund those payments
  from the Razorpay dashboard.

## Project layout

```
market/            Flask app: config, models, blueprints (api.py, routes.py), cart/checkout rules, CLI
  templates/       Jinja pages
migrations/        Alembic migrations
frontend/          React + TypeScript SPA (Vite)
  src/api/         typed API client
  src/components/  storefront, drawer, cart, payment window, drying line
tests/             pytest suite (API, checkout, config, web pages)
scripts/smoke.sh   end-to-end smoke test against a running server
```

## License

[MIT](LICENSE)
