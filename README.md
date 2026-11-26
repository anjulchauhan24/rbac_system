# RBAC System

[GitHub repository](https://github.com/anjulchauhan24/rbac_system)

## Problem statement

Sales, managers, and HR often work with the same business records, but each team needs a different level of access. Sales needs to import and find records quickly. Managers need to review corrections and deletions before they affect shared data. HR needs to assign roles and deactivate accounts as people change jobs or leave. A shared spreadsheet makes it hard to enforce those boundaries without slowing everyone down.

RBAC System gives each team the access it needs through two APIs. Sales can upload and search records, then submit an update or deletion for manager approval. Managers can act directly or resolve requests, and HR manages accounts and roles. Each protected request checks the user's current role and account status so access changes take effect on the next request.

## Tech stack

| Layer | Technology | How it is used |
| --- | --- | --- |
| API | ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-00796B?style=flat-square&logo=fastapi&logoColor=white) ![Pydantic](https://img.shields.io/badge/Pydantic-A91B4B?style=flat-square&logo=pydantic&logoColor=white) | FastAPI serves the Auth and Data APIs through Uvicorn. Pydantic validates request and response models. |
| Database | ![MongoDB](https://img.shields.io/badge/MongoDB-00684A?style=flat-square&logo=mongodb&logoColor=white) | PyMongo connects to the account and data databases. MongoDB stores users, category records, and change requests. |
| Authentication | ![JSON Web Tokens](https://img.shields.io/badge/JSON%20Web%20Tokens-30363D?style=flat-square&logo=jsonwebtokens&logoColor=white) | `python-jose` signs and verifies JWTs. Passlib and bcrypt handle password hashing. |
| Spreadsheets | ![pandas](https://img.shields.io/badge/pandas-150458?style=flat-square&logo=pandas&logoColor=white) | pandas reads upload files and generates CSV exports. openpyxl and xlrd support Excel imports. |

See the pinned [dependency manifest](requirements.txt) for package versions.

## Features

- **Authentication and user administration.** JSON login issues a signed JWT. HR creates users, assigns roles, updates account details, and toggles account access. Managers can look up users.
- **Data management.** CSV and Excel uploads append rows to MongoDB category collections. Users can discover categories, inspect fields, search with pagination, and download a category as CSV. Managers can update or delete rows or drop a category.
- **Change review.** Salespeople request updates or deletions and track their own requests. Managers review pending requests and approve or reject them.

## Architecture

```mermaid
flowchart LR
    Client["API client or Swagger UI"]
    Auth["Auth Service"]
    Data["Data Service"]
    Parser["CSV and Excel processing"]
    Users[("MongoDB auth database: users")]
    Records[("MongoDB data database: category collections and change_requests")]

    Client -->|Login and user administration| Auth
    Auth -->|Returns JWT| Client
    Client -->|Bearer JWT and data requests| Data
    Auth -->|Read and write accounts| Users
    Data -->|Load current account and role| Users
    Data -->|Process uploads and exports| Parser
    Parser -->|Append rows and read for export| Records
    Data -->|Search, edit, and review changes| Records
```

- **API client.** Signs in to Auth and sends the resulting token to protected endpoints on either service.
- **Auth Service.** Verifies bcrypt password hashes, signs JWTs, and manages accounts in the `users` collection.
- **Data Service.** Validates JWTs locally using the same `SECRET_KEY` and `ALGORITHM` as Auth. It reads the current account from MongoDB and checks the route's role requirements. The two services communicate through the shared auth database.
- **Spreadsheet processing.** Converts uploaded rows into MongoDB documents and builds CSV exports in memory.
- **MongoDB.** Keeps accounts in the auth database. The data database holds category collections and the `change_requests` collection.

### Users, roles, permissions, and records

```mermaid
erDiagram
    USER }o--|| ROLE : has
    ROLE }|--|{ ROUTE_PERMISSION : grants
    CATEGORY ||--o{ DATA_ROW : contains
    USER ||--o{ DATA_ROW : uploads
    USER ||--o{ CHANGE_REQUEST : submits
    USER |o--o{ CHANGE_REQUEST : resolves
    DATA_ROW |o--o{ CHANGE_REQUEST : targeted_by

    USER {
        ObjectId _id
        string username
        string email
        string role
        boolean is_active
    }
    DATA_ROW {
        ObjectId _id
        string added_by
        string added_by_role
        string uploaded_at
    }
    CHANGE_REQUEST {
        ObjectId _id
        string requester_username
        string category
        string doc_id
        string action
        string status
        string resolved_by
    }
```

Each user stores one role in `users.role`. The role and route permission entities in the diagram represent the three configured roles and the access rules declared in the routers. Categories map to MongoDB collections. Change requests refer to a row by `category` and `doc_id`, and retain that reference if the row is deleted. User references in rows and requests are stored as usernames.

Roles apply across categories in one shared data database. Categories group records, and the APIs provide no tenant, per-category membership, or row-ownership permissions. The salesperson's `GET /data/change-requests/my` view is scoped to the signed-in username. Managers can list all requests.

## Workflows

### Sign in and authorize a protected request

```mermaid
flowchart TD
    Login["POST /auth/login with username and password"] --> Password{"User found and bcrypt password matches?"}
    Password -->|No| BadLogin["401 invalid credentials"]
    Password -->|Yes| LoginActive{"Account active?"}
    LoginActive -->|No| BlockLogin["403 account deactivated"]
    LoginActive -->|Yes| Token["Return signed JWT with sub, user_id, role, and exp"]
    Token --> Verify["GET /auth/verify checks token and active account"]
    Verify -->|Valid and active| Identity["Return current role and identity"]
    Verify -->|Invalid token or inactive or missing account| VerifyError["401 verification failed"]
    Token --> Profile["GET /auth/me checks token and finds account"]
    Profile -->|Found| UserInfo["Return profile with is_active"]
    Profile -->|Invalid token or missing account| ProfileError["401 invalid token or 404 account not found"]
    Token --> Request["Call a protected endpoint"]
    Request --> Bearer{"Bearer header present?"}
    Bearer -->|No| HeaderDenied["403 from HTTPBearer"]
    Bearer -->|Yes| Valid{"JWT valid and unexpired with a subject?"}
    Valid -->|No| BadToken["401 invalid token"]
    Valid -->|Yes| Active{"Active account found by subject?"}
    Active -->|No| Inactive["401 account missing or inactive"]
    Active -->|Yes| Allowed{"Current database role accepted or only login required?"}
    Allowed -->|No| Forbidden["403 role denied"]
    Allowed -->|Yes| Run["Run the route handler"]
```

Protected routes use the current database account each time. A role change or deactivation takes effect on the next protected request even if the client is still holding an older, unexpired token.

### Create accounts, assign roles, and manage access

```mermaid
flowchart TD
    Request["Call a /users/ route with a bearer token"] --> Allowed{"Current role allowed for this route?"}
    Allowed -->|No| Denied["403 role denied"]
    Allowed -->|Yes| Action{"Action"}
    Action -->|List or view as HR or manager| Read["Return user metadata"]
    Action -->|Create as HR| Create["Validate role and check username and email"]
    Create -->|Valid and unique| Insert["Hash password and create active user"]
    Action -->|Edit as HR| Edit["Find account and validate changes"]
    Edit -->|Valid| Update["Save email, hashed password, or role"]
    Action -->|Toggle as HR| Toggle["Find account and block self-toggle"]
    Toggle -->|Valid| Status["Flip is_active"]
    Create -->|Invalid role or duplicate account| Invalid["400 validation error or 409 conflict"]
    Read -->|Invalid ID or missing account| Target["400 invalid ID or 404 account not found"]
    Edit -->|Invalid ID or missing account| Target
    Edit -->|Invalid role or duplicate email| Invalid
    Toggle -->|Invalid ID or missing account| Target
    Toggle -->|Own account| Self["400 self-toggle denied"]
```

### Upload, look up, export, and edit records

```mermaid
flowchart TD
    Start["Pass the /data/ route's authorization checks"] --> Action{"Data action"}
    Action -->|Upload| Form{"Valid category fields, file type, and data rows?"}
    Form -->|No| BadUpload["400 invalid upload"]
    Form -->|Yes| Insert["Parse file, set uploader metadata, append rows"]
    Insert -->|Saved| Summary["Return created or appended counts"]
    Insert -->|Unexpected processing or storage error| Failed["500 upload failed"]
    Action -->|List categories| Listing["Return category names or counts and fields"]
    Action -->|Search, fields, or download| Exists{"Category has rows?"}
    Exists -->|No| Missing["404 category not found"]
    Exists -->|Yes| Read["Return a search page, fields, or CSV export"]
    Read -->|Search error| SearchError["400 search failed"]
    Action -->|Direct update or delete as manager| Target{"Valid input and target found?"}
    Target -->|No| BadTarget["400 invalid input or 404 target not found"]
    Target -->|Yes| Write["Update or delete a row, or drop a category"]
```

The predefined categories are `salon`, `supermarket`, `restaurant`, `pharmacy`, and `electronics`. The upload accepts multipart `file` and `category` fields. Use `category=others` with a nonblank `custom_category` for a named custom collection. Uploads replace any incoming `added_by`, `added_by_role`, and `uploaded_at` columns with server-generated values. Search uses a case-insensitive regular expression and defaults to `page=1` and `page_size=50` with a maximum page size of 500. Search results expose MongoDB `_id` as `id`.

### Request and review a change

```mermaid
flowchart TD
    Sales["Salesperson submits update or delete request"] --> Input{"Valid action, target, and update data?"}
    Input -->|No| BadRequest["400 invalid input or 404 target not found"]
    Input -->|Yes| Pending["Save pending request with requester username"]
    Pending --> Own["Salesperson checks their own requests"]
    Pending --> Review["Manager lists requests, optionally by status_filter"]
    Review --> Check{"Valid decision and request ID?"}
    Check -->|No| BadDecision["400 invalid decision or ID"]
    Check -->|Yes| State{"Is the request still pending?"}
    State -->|Request missing| Missing["404 request not found"]
    State -->|Already resolved| Conflict["409 already resolved"]
    State -->|Pending and rejected| Reject["Record rejected without changing the row"]
    State -->|Pending and approved| Apply["Apply requested update or delete"]
    Apply -->|Invalid update or missing row| Failed["400 apply failed, request stays pending"]
    Apply -->|Success| Approve["Record approved and return action result"]
    Approve --> Metadata["Save resolver username and resolution time"]
    Reject --> Metadata
```

## API reference

All `/users/` and `/data/` operations use `Authorization: Bearer <JWT>`. FastAPI returns `422` for missing required inputs or inputs that fail request validation. Each service exposes a public `GET /health` and its Swagger UI at `/docs`.

### Auth Service (port 8001 by default)

| Method and path | Access | Behavior |
| --- | --- | --- |
| `POST /auth/login` | Public | Accepts JSON `username` and `password`. Returns `access_token`, `token_type`, `username`, `role`, and `user_id`. |
| `GET /auth/verify?token=…` | JWT query parameter | Checks the token and returns the active user's current role and identity. |
| `GET /auth/me?token=…` | JWT query parameter | Returns the current user profile, including `is_active`, for an existing account. |
| `POST /users/` | `hr` | Creates an active account from `username`, `email`, `password`, and `role`. |
| `GET /users/` | `hr`, `manager` | Lists accounts. |
| `GET /users/{user_id}` | `hr`, `manager` | Retrieves an account by MongoDB ID. |
| `PUT /users/{user_id}` | `hr` | Updates any supplied `email`, `password`, or `role`. |
| `PATCH /users/{user_id}/toggle-active` | `hr` | Flips the target account's active status. |

### Data Service (port 8000 by default)

| Method and path | Access | Behavior |
| --- | --- | --- |
| `GET /data/categories` | Active user | Lists predefined and existing categories. |
| `GET /data/` | Active user | Lists stored categories, row counts, and fields. |
| `GET /data/{category}/fields` | Active user | Lists fields from the first stored row, excluding uploader metadata. |
| `GET /data/{category}/search` | `manager`, `salesperson`, `hr` | Searches using `q`, optional `field`, `page`, and `page_size`. Without `field`, searches string fields inferred from the first row. |
| `GET /data/{category}/download` | `manager`, `salesperson`, `hr` | Exports the full category as CSV. |
| `POST /data/upload` | `manager`, `salesperson` | Uploads `.csv`, `.xlsx`, or `.xls` as multipart form data. |
| `PUT /data/{category}/{doc_id}` | `manager` | Updates a row from a JSON `updates` object. Its ID and upload metadata are protected. |
| `DELETE /data/{category}/{doc_id}` | `manager` | Deletes one row. |
| `DELETE /data/{category}` | `manager` | Drops the category collection and its rows. |
| `POST /data/change-request` | `salesperson` | Accepts `category`, `doc_id`, `action`, and `reason`. An `update` requires a nonempty `new_data` object. |
| `GET /data/change-requests/my` | `salesperson` | Lists requests submitted by the signed-in user. |
| `GET /data/change-requests/all` | `manager` | Lists all requests, with optional `status_filter`. |
| `POST /data/change-requests/{request_id}/resolve` | `manager` | Accepts `{"decision":"approved"}` or `{"decision":"rejected"}`. |

## Local setup

Use Python 3.10 with `pip` and a running MongoDB instance. The quickstart assumes an isolated local MongoDB instance reachable at `127.0.0.1:27017` and uses the bundled Swagger UI. Run commands from the repository root.

```sh
python -m venv .venv
```

If `python` points to another version on Windows, use `py -3.10 -m venv .venv`. Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash, then install the dependencies.

```sh
python -m pip install -r requirements.txt
```

Set the following values in your process environment or in the repository-root `.env`. Both services prefer existing process variables over values in `.env`. The repository tracks `.env`, so keep local edits out of commits and avoid putting real credentials in tracked files.

| Variable | Local example | Required or default |
| --- | --- | --- |
| `SECRET_KEY` | `replace-with-locally-generated-random-hex` | Required. Use the same random key in both services. |
| `MONGODB_URL` | `mongodb://127.0.0.1:27017` | Required. Both services use this MongoDB instance. |
| `MONGODB_AUTH_DB_NAME` | `rbac_auth_local` | Required. Shared account database. |
| `MONGODB_DATA_DB_NAME` | `rbac_data_local` | Required by the Data Service and seed script. |
| `ALGORITHM` | `HS256` | Defaults to `HS256`. Keep it consistent between services. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `480` | Defaults to `480`. Auth uses it for issued tokens. |
| `AUTH_SERVICE_PORT` | `8001` | Defaults to `8001`. |
| `DATA_SERVICE_PORT` | `8000` | Defaults to `8000`. |

Generate the `SECRET_KEY` with `python -c "import secrets; print(secrets.token_hex(32))"`. With MongoDB running, seed the three local demo accounts and start the services. The seed script skips usernames that already exist, then prints the demo usernames and passwords. Use it against a fresh local database for the quickstart.

```sh
python init_db.py
```

```sh
# Terminal 1, with the virtual environment active
python run_auth.py
```

```sh
# Terminal 2, with the virtual environment active
python run_data.py
```

The launchers bind to `0.0.0.0` with reload enabled. Keep the demo accounts on an isolated development instance. The application also enables wildcard CORS and serves HTTP through these launchers.

## Quickstart and smoke test

This checkout has no automated test suite. With both services running, use these commands for liveness and check authorization through Swagger UI. Use `curl.exe` in Windows PowerShell.

```sh
curl -fsS http://localhost:8001/health
curl -fsS http://localhost:8000/health
curl -i http://localhost:8000/data/categories
```

The first two responses report `status: ok` with `service: auth` and `service: data` respectively. The third should return `403` because the request has no bearer credentials.

1. In [Auth Swagger UI](http://localhost:8001/docs), run `POST /auth/login` with the seeded `salesperson` username and the demo password from `init_db.py` output. Copy `access_token`.
2. In [Data Swagger UI](http://localhost:8000/docs), choose **Authorize** and paste the token value. Save the snippet below as `smoke.csv` and use it as the `file` for `POST /data/upload` with `category=salon`. The response should report one added row. The repository also includes a [sample salon CSV](data/salon.csv).
3. Call `GET /data/salon/search` with `q=Demo Client` and `field=client_name`. Copy the matching row's `id`. Try `PUT /data/salon/{doc_id}` with that ID and `{"updates":{"notes":"Reviewed"}}`. With the salesperson token, expect `403`.
4. Run `POST /data/change-request` with `category: salon`, `doc_id` set to that row's ID, `action: update`, `reason: Smoke test`, and `new_data: {"notes":"Reviewed"}` as JSON. Copy the returned `request_id`. The request should appear as `pending` in `GET /data/change-requests/my`.
5. Sign in as the seeded `manager`, switch the Data Swagger authorization to that token, and call `POST /data/change-requests/{request_id}/resolve` with `{"decision":"approved"}`. Run the same search and confirm the row now has `notes: Reviewed`. `GET /data/change-requests/all` with `status_filter=approved` should include the request.
6. Sign in as the seeded `hr` user and authorize in Auth Swagger UI. Create a disposable account with `POST /users/` using a fresh username, an `example.test` email, a locally chosen password, and `role: salesperson`. Log in as that user, then use the HR token to change the role to `manager` via `PUT /users/{user_id}`. The disposable user's existing token should now work on `GET /data/change-requests/all`. Toggle the disposable account inactive with `PATCH /users/{user_id}/toggle-active` as HR and repeat the Data request with the disposable user's token. Expect `401`.

```csv
client_name,notes
Demo Client,Pending review
```

## Troubleshooting and limitations

- **Missing environment variables or MongoDB startup errors.** Check the variable names and confirm `MONGODB_URL` can reach MongoDB. Auth creates user indexes at startup, and Data creates indexes on `change_requests`.
- **A script raises `UnicodeEncodeError` on Windows.** In PowerShell, set `$env:PYTHONIOENCODING = 'utf-8'` before running the script, especially if its console output is redirected.
- **Demo login fails after reseeding.** `init_db.py` leaves existing accounts and passwords in place. If the demo password no longer matches, use the account's current password or seed a fresh local auth database.
- **A protected call returns `401` or `403`.** For `401`, sign in again and check that both services use the same signing settings and that the account is active. For `403`, check for a Bearer header and confirm the current role is allowed on the route.
- **Search, download, or field lookup returns `404`.** Upload rows first. A predefined category may appear in `/data/categories` before it contains data. A search with zero matches in a populated category returns an empty `data` list.
- **Uploads grow the collection.** Re-uploading the same file appends rows again. Uploads and full CSV exports are built in memory, and search field discovery uses the first row of the collection.
- **Manager approval uses two database writes.** The service changes the target row first and records the request resolution separately, without a transaction. If an approval fails midway, check both the row and the request status before retrying.

## Source map

- Auth entry point, route handlers, and access checks are in [run_auth.py](run_auth.py), [auth_service/main.py](auth_service/main.py), [auth routes](auth_service/routers/auth.py), [user routes](auth_service/routers/users.py), and [Auth dependencies](auth_service/dependencies.py).
- Data entry point, routes, and MongoDB-backed spreadsheet operations are in [run_data.py](run_data.py), [data_service/main.py](data_service/main.py), [data routes](data_service/routers/data.py), [Data dependencies](data_service/dependencies.py), and [file handler](data_service/utils/file_handler.py).
- Settings, database connections, and account bootstrap are in [Auth config](auth_service/config.py), [Data config](data_service/config.py), [Auth database](auth_service/database.py), [Data database](data_service/database.py), and [init_db.py](init_db.py).
