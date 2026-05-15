# RBAC System – Auth + Data Services

A role-based access control (RBAC) backend split into two FastAPI microservices
that share a SQLite database and a JWT secret.

---

## Architecture

```
Client
  │
  ├─► POST /auth/login  ──► Auth Service (port 8001)
  │         returns JWT          │
  │                              └─ verifies credentials against shared DB
  │
  └─► Any /data/* or /users/*  ──► Data Service (port 8000)
        Authorization: Bearer <JWT>    │
                                       └─ decodes JWT with shared secret
                                          checks role, performs action,
                                          reads/writes CSV files in data/
```

### Shared components
| File | Purpose |
|------|---------|
| `shared/config.py` | Constants: SECRET_KEY, DB URL, categories, roles |
| `shared/models.py` | SQLAlchemy ORM: `Role`, `User`, `ChangeRequest` |
| `shared/database.py` | Engine + `get_db()` dependency |
| `shared/security.py` | `get_password_hash`, `verify_password`, `create_access_token`, `decode_token` |

---

## Roles & Permissions

| Action | Manager | Salesperson | HR |
|--------|:-------:|:-----------:|:--:|
| Login | ✅ | ✅ | ✅ |
| Read CSV data | ✅ | ✅ | ✅ |
| Upload CSV / Excel | ✅ | ✅ | ❌ |
| Update a row directly | ✅ | ❌ | ❌ |
| Delete a row directly | ✅ | ❌ | ❌ |
| Submit change request (update/delete) | ❌ | ✅ | ❌ |
| Approve / reject change requests | ✅ | ❌ | ❌ |
| Create new users | ❌ | ❌ | ✅ |
| List / view users | ✅ | ❌ | ✅ |
| Activate / deactivate users | ❌ | ❌ | ✅ |

---

## Predefined Categories

`salon` · `supermarket` · `restaurant` · `pharmacy` · `electronics`

Use `category=others` with `custom_category=<name>` in the upload endpoint to
create a brand-new category on the fly.

---

## Quick Start

### 1. Install dependencies
```bash
cd rbac_system/
pip install -r requirements.txt
```

### 2. Initialise the database & seed data
```bash
python init_db.py
```
Creates `rbac.db` with three roles and three default users (see output for credentials).

### 3. Start the Auth Service
```bash
PYTHONPATH=. uvicorn auth_service.main:app --port 8001 --reload
```

### 4. Start the Data Service (new terminal)
```bash
PYTHONPATH=. uvicorn data_service.main:app --port 8000 --reload
```

### 5. Interactive API docs
- Auth Service → http://localhost:8001/docs
- Data Service → http://localhost:8000/docs

---

## Default Credentials

| Role | Username | Password |
|------|----------|----------|
| Manager | `manager_admin` | `Manager@2024` |
| HR | `hr_admin` | `HRAdmin@2024` |
| Salesperson | `sales_john` | `Sales@2024` |

---

## API Reference

### Auth Service (port 8001)

#### `POST /auth/login`
```json
{ "username": "manager_admin", "password": "Manager@2024" }
```
Returns:
```json
{
  "access_token": "<JWT>",
  "token_type": "bearer",
  "username": "manager_admin",
  "role": "manager",
  "user_id": 1
}
```

#### `GET /auth/verify?token=<JWT>`
Verifies a token. Returns `{ "valid": true, "username": "...", "role": "..." }`.

#### `GET /auth/me?token=<JWT>`
Returns full user info for the token owner.

---

### Data Service (port 8000)
All endpoints require `Authorization: Bearer <JWT>`.

#### Categories

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/data/` | all | List all categories + row counts |
| GET | `/data/categories` | all | Predefined + existing categories |

#### Data CRUD

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| GET | `/data/{category}?page=1&page_size=50` | all | Read paginated rows |
| POST | `/data/upload` | manager, salesperson | Upload CSV or Excel |
| PUT | `/data/{category}/{row_id}` | manager | Update row fields |
| DELETE | `/data/{category}/{row_id}` | manager | Delete a row |

**Upload form fields:**
- `file` – the CSV or Excel file
- `category` – one of the predefined names, or `"others"`
- `custom_category` – required only when `category="others"`

**Update body:**
```json
{ "updates": { "price": 55.00, "payment_status": "paid" } }
```

#### Change Requests (salesperson ↔ manager workflow)

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/data/change-request` | salesperson | Ask manager to update/delete |
| GET | `/data/change-requests/my` | salesperson | View own requests |
| GET | `/data/change-requests/all` | manager | View all requests |
| POST | `/data/change-requests/{id}/resolve` | manager | Approve or reject |

**Submit change request body:**
```json
{
  "category": "salon",
  "row_id": 3,
  "action": "update",
  "reason": "Wrong price entered",
  "new_data": { "price": 60.00 }
}
```

**Resolve body:**
```json
{ "decision": "approved" }
```

#### Users (HR)

| Method | Path | Roles | Description |
|--------|------|-------|-------------|
| POST | `/users/` | hr | Create new user |
| GET | `/users/` | hr, manager | List all users |
| GET | `/users/{id}` | hr, manager | Get one user |
| PUT | `/users/{id}` | hr | Update email / password / role |
| PATCH | `/users/{id}/toggle-active` | hr | Enable / disable account |

**Create user body:**
```json
{
  "username": "jane_sales",
  "email": "jane@company.com",
  "password": "SecurePass@1",
  "role": "salesperson"
}
```

---

## CSV File Behaviour

- Each category maps to `data/<category>.csv`
- Uploading to an **existing** category **appends** rows; columns are aligned (missing ones become empty).
- Uploading to a **new** category creates the file.
- Every row carries three metadata columns automatically added at upload time:

  | Column | Value |
  |--------|-------|
  | `added_by` | uploader's username |
  | `added_by_role` | uploader's role |
  | `uploaded_at` | UTC timestamp |

- Row IDs are **0-based integer indices** (shown as `row_id` in read responses).
  After a delete the indices are compacted — always fetch fresh data before
  referencing a row_id.

---

## Project Structure

```
rbac_system/
├── shared/
│   ├── config.py       # constants
│   ├── database.py     # SQLAlchemy engine + get_db
│   ├── models.py       # ORM models (Role, User, ChangeRequest)
│   └── security.py     # password hashing + JWT
├── auth_service/
│   ├── schemas.py
│   └── main.py         # FastAPI app – port 8001
├── data_service/
│   ├── dependencies.py # get_current_user, require_roles
│   ├── main.py         # FastAPI app – port 8000
│   ├── routers/
│   │   ├── data.py     # /data/* endpoints
│   │   └── users.py    # /users/* endpoints
│   └── utils/
│       └── file_handler.py  # CSV / Excel read-write helpers
├── data/
│   └── salon.csv       # pre-seeded salon data
├── init_db.py          # bootstrap script
└── requirements.txt
```
