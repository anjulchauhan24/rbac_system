# RBAC System — Auth + Data Services

Role-based access control backend with two FastAPI microservices and MongoDB.

---

## Architecture

```
Client
  │
  ├─► POST /auth/login ──► Auth Service (port from .env)
  │        returns JWT
  │
  └─► /data/* or /users/* ──► Data Service (port from .env)
        Authorization: Bearer <JWT>
            │
            └─ decodes JWT with shared SECRET_KEY (from .env)
               checks role → reads/writes CSV files
               manages users in MongoDB
```

---

## Project Structure

```
rbac_system/
├── .env                          ← ALL secrets (never commit)
├── .env.example                  ← safe template to commit
├── .gitignore
├── requirements.txt
├── init_db.py                    ← run once to seed MongoDB
├── run_auth.py                   ← start Auth Service
├── run_data.py                   ← start Data Service
├── check.py                      ← pre-flight diagnostic
│
├── shared/
│   ├── _path_setup.py            ← sys.path fix (Windows/Mac/Linux)
│   ├── config.py                 ← loads everything from .env
│   ├── database.py               ← MongoDB client + indexes
│   └── security.py               ← JWT + password hashing
│
├── auth_service/
│   ├── schemas.py
│   └── main.py                   ← FastAPI app (port 8001)
│
├── data_service/
│   ├── dependencies.py           ← get_current_user, require_roles
│   ├── main.py                   ← FastAPI app (port 8000)
│   ├── routers/
│   │   ├── data.py               ← /data/* endpoints
│   │   └── users.py              ← /users/* endpoints
│   └── utils/
│       └── file_handler.py       ← CSV/Excel read-write
│
└── data/
    └── salon.csv                 ← pre-seeded salon data (15 rows)
```

---

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure `.env`
```bash
cp .env.example .env
# Edit .env — set SECRET_KEY, MONGODB_URL, etc.
```

### 3. Start MongoDB
Make sure MongoDB is running on the URL set in `.env` (default: `mongodb://localhost:27017`).

### 4. Seed the database
```bash
python init_db.py
```

### 5. Run pre-flight check
```bash
python check.py
```
All items should show `OK`. If MongoDB shows `FAIL`, check that it is running.

### 6. Start the services
```bash
# Terminal 1
python run_auth.py

# Terminal 2
python run_data.py
```

### 7. Open Swagger UI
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

## Role Permissions

| Action | Manager | Salesperson | HR |
|--------|:-------:|:-----------:|:--:|
| Login | ✅ | ✅ | ✅ |
| Read CSV data | ✅ | ✅ | ✅ |
| Upload CSV / Excel | ✅ | ✅ | ❌ |
| Update a row directly | ✅ | ❌ | ❌ |
| Delete a row directly | ✅ | ❌ | ❌ |
| Submit change request | ❌ | ✅ | ❌ |
| Approve / reject requests | ✅ | ❌ | ❌ |
| Create users | ❌ | ❌ | ✅ |
| List / view users | ✅ | ❌ | ✅ |
| Activate / deactivate users | ❌ | ❌ | ✅ |

---

## API Reference

### Auth Service

| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/login` | Login → returns JWT |
| GET | `/auth/verify?token=<JWT>` | Verify a token |
| GET | `/auth/me?token=<JWT>` | Current user info |
| GET | `/health` | Liveness probe |

**Login body:**
```json
{ "username": "manager_admin", "password": "Manager@2024" }
```

---

### Data Service
All endpoints require `Authorization: Bearer <JWT>`.

**Data endpoints:**

| Method | Path | Roles |
|--------|------|-------|
| GET | `/data/` | all |
| GET | `/data/categories` | all |
| GET | `/data/{category}?page=1&page_size=50` | all |
| POST | `/data/upload` | manager, salesperson |
| PUT | `/data/{category}/{row_id}` | manager |
| DELETE | `/data/{category}/{row_id}` | manager |

**Upload form fields:**
- `file` — CSV or Excel file
- `category` — predefined name or `others`
- `custom_category` — required when `category=others`

**Change request endpoints:**

| Method | Path | Roles |
|--------|------|-------|
| POST | `/data/change-request` | salesperson |
| GET | `/data/change-requests/my` | salesperson |
| GET | `/data/change-requests/all` | manager |
| POST | `/data/change-requests/{id}/resolve` | manager |

**User endpoints:**

| Method | Path | Roles |
|--------|------|-------|
| POST | `/users/` | hr |
| GET | `/users/` | hr, manager |
| GET | `/users/{id}` | hr, manager |
| PUT | `/users/{id}` | hr |
| PATCH | `/users/{id}/toggle-active` | hr |

---

## Categories

Predefined: `salon` · `supermarket` · `restaurant` · `pharmacy` · `electronics`

Use `category=others` + `custom_category=<name>` in the upload form to create any new category on the fly.

Every uploaded row automatically gets these columns appended:

| Column | Value |
|--------|-------|
| `added_by` | uploader's username |
| `added_by_role` | uploader's role |
| `uploaded_at` | UTC timestamp |
