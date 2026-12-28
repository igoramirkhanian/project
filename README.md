# Store Management & Bonus Accrual Backend

[![Quality Gate](https://github.com/igoramirkhanian/project/actions/workflows/quality-gate.yml/badge.svg)](https://github.com/igoramirkhanian/project/actions/workflows/quality-gate.yml)

A Python backend project for store management, store authentication, purchase processing, bonus accrual, credential lifecycle operations, and asynchronous email delivery.

Repository: https://github.com/igoramirkhanian/project

## Table of contents

- [Project overview](#project-overview)
- [Main capabilities](#main-capabilities)
- [Technology stack](#technology-stack)
- [Architecture](#architecture)
- [Core business workflows](#core-business-workflows)
- [HTTP API](#http-api)
- [Security](#security)
- [Persistence and transactions](#persistence-and-transactions)
- [Email delivery](#email-delivery)
- [Testing strategy](#testing-strategy)
- [Automated quality gate](#automated-quality-gate)
- [Repository structure](#repository-structure)
- [Configuration](#configuration)
- [Development setup](#development-setup)
- [Running the email worker](#running-the-email-worker)
- [Running the HTTP API](#running-the-http-api)
- [Operational scripts](#operational-scripts)
- [Current implementation notes](#current-implementation-notes)
- [Technical documentation](#technical-documentation)

## Project overview

The application provides a backend foundation for a store-based bonus system.

Stores authenticate with individual API credentials and submit customer purchases. The backend validates the store identity, persists incoming purchases, runs the accrual workflow, and maintains bonus calculation records, a bonus ledger, and client balance projections.

The system also contains store onboarding and credential lifecycle workflows. Confirmation messages are placed in a persistent email outbox and delivered separately by an SMTP worker. This separates business operations from the availability of the external mail server.

The codebase is organized around explicit domain, application, infrastructure, and HTTP API boundaries. The project includes unit, integration, infrastructure, and API tests, together with automated static analysis and architecture checks.

This repository is a software development project and technical portfolio. The setup notes below distinguish commands that are currently supported by repository files from runtime steps that still require environment-specific configuration.

## Main capabilities

### Store management

- Create a store through an administrator-protected endpoint.
- Change a store's status.
- Issue store API credentials.
- Revoke individual credentials.
- Authenticate a store using its API key.
- Check the store's active status as part of authentication.
- Provide a store login endpoint that accepts an email address and API key.

### Store registration

- Create a registration request.
- Generate a six-digit confirmation code.
- Store a keyed HMAC-SHA256 digest of the confirmation code rather than the raw code.
- Confirm a registration request.
- Resend a confirmation code.
- Query registration request status.
- Create the store and its credential as part of the confirmation workflow.

### Credential lifecycle

The API contains separate workflows for:

- Credential recovery requests, confirmation, and status checks.
- Credential rotation requests, confirmation, and status checks.
- Administrator-driven credential issuance and revocation.

Credential recovery and rotation use operation identifiers and confirmation workflows. The exact request and response contracts are defined by the DTOs and route handlers.

### Purchase processing and bonus accrual

- Accept purchase batches for the authenticated store.
- Associate purchases with the authenticated store on the server side.
- Ignore duplicate purchase identifiers instead of inserting them again.
- Run the accrual cycle for eligible active purchases.
- Apply an individual maximum accrual limit to each purchase.
- Maintain calculation records and bonus ledger entries.
- Maintain client bonus balance projections.
- Retrieve purchases belonging to the authenticated store.
- Calculate a submitted purchase batch without sending it through the normal persistence workflow.

### Idempotent purchase requests

The purchase endpoint optionally accepts an \`Idempotency-Key\` header.

- A repeated key with the same canonical purchase data does not execute the same operation again.
- Reusing the same key with different purchase data produces a conflict.
- A request fingerprint is calculated from the purchase identifiers, client identifiers, and values.
- The idempotency record and purchase processing participate in the transaction.

This is intended to protect the processing workflow from accidental duplicate execution, for example when a client retries a request after a network interruption.

### Asynchronous email delivery

- Business workflows write encrypted email payloads to a SQLite outbox.
- A separate worker claims due messages in batches.
- SMTP delivery is performed outside the request-handling workflow.
- Temporary delivery failures are scheduled for retry.
- Stale processing claims can be released.
- Message state is updated using expected claim and attempt values to avoid overwriting a newer worker state.
- Invalid or undecryptable payloads are marked as permanent failures.

## Technology stack

| Area | Technologies and components |
|---|---|
| Language | Python 3.14 in the CI workflow |
| HTTP API | FastAPI |
| Data validation and DTOs | Pydantic |
| Persistence | SQLite, repository pattern |
| Domain calculations | Python \`Decimal\`, NumPy-based calculation adapter |
| Security | \`cryptography\` / Fernet, HMAC-SHA256, SHA-256, Python \`secrets\` |
| Email | SMTP, persistent email outbox |
| Testing | Pytest, pytest-cov, HTTPX |
| Static analysis | Ruff, Mypy, Pyright |
| Formatting | Black |
| Security analysis | Bandit |
| Dead-code analysis | Vulture |
| Architecture checks | Import Linter |
| CI | GitHub Actions |
| Version control | Git and GitHub |

The active calculation adapter is named \`NumpyDaskDistributionCalculator\`, but its current implementation uses NumPy arrays and does not call Dask. Dask is present in the dependency set; this README does not claim that the current calculation path executes Dask workloads.

## Architecture

The project follows a layered architecture inspired by Clean Architecture and the Dependency Rule.

\`\`\`text
                 HTTP clients
                      |
                      v
              +---------------+
              |   API layer   |
              |    api/       |
              +---------------+
                      |
                      v
             +-----------------+
             | Application     |
             | use cases,      |
             | ports, DTOs     |
             +-----------------+
                      |
                      v
                +-----------+
                |  Domain   |
                | entities, |
                | rules     |
                +-----------+

       Infrastructure implements application ports
       and provides external technical adapters:

       +------------------------------------------+
       | infrastructure/                          |
       | SQLite repositories | SMTP | Fernet      |
       | HMAC challenge provider | calculators    |
       +------------------------------------------+
\`\`\`

### Domain layer — \`domain/\`

Contains business entities, value/state models, and domain rules. Examples include:

- \`Store\` and \`StoreCredential\`
- \`Purchase\` and \`PurchaseStatus\`
- \`BonusLedgerEntry\` and bonus operation types
- \`ClientBonusBalance\`
- Registration, credential recovery, credential rotation, and store deletion request models
- Email outbox message and status models
- Distribution rules and related domain abstractions

The domain layer is intended to remain independent of FastAPI, SQLite, SMTP, and other infrastructure details.

### Application layer — \`application/\`

Contains use cases and the interfaces they depend on. Examples include:

- Store registration, authentication, login, status changes, and credential operations
- Purchase ingestion and accrual-cycle orchestration
- Bonus ledger initialization and calculation recording
- Purchase request hashing and idempotency handling
- Email outbox writing and pending-message processing
- Repository and service protocols
- Request/response DTOs and mapping logic

Application use cases coordinate work through abstractions rather than embedding HTTP or SQL details in business workflows.

### Infrastructure layer — \`infrastructure/\`

Contains concrete technical implementations:

- SQLite repositories for stores, credentials, purchases, calculations, ledger entries, balances, registration requests, recovery requests, rotation requests, and email outbox messages
- SQLite Unit of Work
- Fernet email payload encryption
- HMAC confirmation challenge provider
- SMTP sender and sender provider
- Encrypted local store credential vault
- NumPy and Decimal distribution calculators
- HTTP client adapter

### API layer — \`api/\`

Contains the FastAPI application, HTTP routes, dependency providers, authentication dependencies, DTO integration, and mapping between HTTP requests and application use cases.

The FastAPI application object is exposed as \`api.main:app\`.

### Tests — \`tests/\`

Tests are grouped by architectural boundary:

- \`tests/domain/\`
- \`tests/application/\`
- \`tests/infrastructure/\`
- \`tests/api/\`
- \`tests/integration/\`

Root-level tests cover command-line scripts and application bootstrap/worker wiring.

## Core business workflows

### 1. Store authentication

1. A store sends its API key in the \`X-API-Key\` request header.
2. The API delegates authentication to an application use case.
3. The supplied key is hashed with SHA-256.
4. The credential repository looks up the corresponding hash.
5. The application verifies that the credential has not been revoked and that the associated store is active.
6. The authenticated store identifier is supplied to the endpoint.

The store identifier used for purchase processing is derived from the authenticated credential, not trusted from the purchase request body.

### 2. Purchase ingestion and accrual

The main purchase workflow is coordinated by \`AddPurchasesAndRunAccrualCycleUseCase\`.

At a high level, it:

1. Opens the Unit of Work transaction.
2. Checks the idempotency record when an idempotency key is supplied.
3. Initializes the store's bonus ledger when required by the configured dependencies.
4. Adds new purchases while avoiding duplicate purchase identifiers.
5. Reads client balances before recalculation.
6. Runs the accrual cycle for active purchases belonging to the store.
7. Reads balances after recalculation.
8. Records balance changes in the bonus ledger and updates balance projections.
9. Records the calculation when calculation tracking is configured.
10. Commits the transaction; an exception causes the Unit of Work to roll it back.

The integration tests cover transaction rollback across related changes, rather than checking only an individual repository call.

### 3. Accrual calculation and limits

The calculation service and the accrual application step are separate responsibilities.

- The configured scale factor is \`Decimal("0.1")\`.
- The configured maximum percentage is \`Decimal("0.25")\` (25%).
- The active calculation adapter uses NumPy \`float64\` arrays for its intermediate calculation.
- A separate \`DecimalDistributionCalculator\` implementation is also present.
- The distribution limiter applies the per-purchase maximum and redistributes excess only within available capacity.
- Final monetary rounding and limit handling are implemented in the application/domain calculation code.

The order of purchases can affect the distribution algorithm. The implementation should not be treated as order-independent or have its mathematical rules changed without reviewing the associated tests and business requirements.

For the complete formulas, rounding rules, edge cases, and examples, see [Accrual and distribution](docs/business-logic/accrual-and-distribution.md).

### 4. Bonus ledger and balance projections

The project separates the history of bonus changes from the current balance view:

- The bonus ledger stores individual balance changes associated with a calculation.
- Client balance projections store the latest balance for efficient retrieval.
- Opening-balance entries support the initial ledger setup.
- Recalculation entries record subsequent changes.

The ledger and projections are coordinated through application use cases and repositories. They can participate in the same Unit of Work transaction as purchase processing.

### 5. Registration and email confirmation

1. A registration request is created.
2. A six-digit confirmation code is generated.
3. The application stores a keyed HMAC-SHA256 digest of the code.
4. The email payload is encrypted before it is written to the outbox.
5. The worker later decrypts the payload and sends it through SMTP.
6. The user submits the confirmation code.
7. The application validates the request status, code digest, expiry, and attempt limits.
8. On successful confirmation, the store and its credential are created.

The confirmation provider requires a pepper of at least 32 bytes when encoded as UTF-8. The pepper is a secret and must be kept separate from the email encryption key and SMTP password.

### 6. Email outbox processing

The email worker is deliberately separate from the API request path.

- It releases eligible stale processing claims.
- It claims due pending messages, with a default batch limit of 100.
- It decrypts and validates the email payload.
- It sends valid messages through the configured SMTP adapter.
- It records successful delivery or schedules a retry after a temporary SMTP failure.
- It marks payloads that cannot be decrypted or validated as permanent failures.

The current command-line worker processes one batch and exits. It is not a continuously running daemon by itself.

## HTTP API

The following routes are registered by the current FastAPI application and its included routers.

### Store administration

| Method | Endpoint | Purpose | Authentication |
|---|---|---|---|
| \`POST\` | \`/stores\` | Create a store | \`X-Admin-API-Key\` |
| \`PATCH\` | \`/stores/{store_id}/status\` | Change store status | \`X-Admin-API-Key\` |
| \`POST\` | \`/stores/{store_id}/credentials\` | Issue a store credential | \`X-Admin-API-Key\` |
| \`DELETE\` | \`/stores/{store_id}/credentials/{credential_id}\` | Revoke a store credential | \`X-Admin-API-Key\` |

### Store login and registration

| Method | Endpoint | Purpose | Authentication |
|---|---|---|---|
| \`POST\` | \`/stores/login\` | Authenticate with email and API key | Credentials in request body |
| \`POST\` | \`/stores/registration\` | Create a registration request | Confirmation workflow |
| \`POST\` | \`/stores/registration/resend\` | Resend registration confirmation | Confirmation workflow |
| \`GET\` | \`/stores/registration/{request_id}/status\` | Read registration status | Request identifier |
| \`POST\` | \`/stores/registration/confirm\` | Confirm registration and issue credentials | Confirmation code |

### Credential recovery

| Method | Endpoint | Purpose |
|---|---|---|
| \`POST\` | \`/stores/credentials/recovery\` | Start credential recovery |
| \`POST\` | \`/stores/credentials/recovery/confirm\` | Confirm recovery |
| \`POST\` | \`/stores/credentials/recovery/status\` | Read recovery status |

### Credential rotation

| Method | Endpoint | Purpose | Authentication |
|---|---|---|---|
| \`POST\` | \`/stores/credentials/rotation\` | Start credential rotation | \`X-API-Key\` |
| \`POST\` | \`/stores/credentials/rotation/confirm\` | Confirm rotation | Confirmation workflow |
| \`POST\` | \`/stores/credentials/rotation/status\` | Read rotation status | Operation data |

### Purchases and calculations

| Method | Endpoint | Purpose | Authentication |
|---|---|---|---|
| \`POST\` | \`/recast\` | Calculate a submitted batch without normal purchase persistence | \`X-API-Key\` |
| \`POST\` | \`/purchases\` | Accept purchases and run the accrual workflow | \`X-API-Key\` |
| \`GET\` | \`/purchases\` | Retrieve purchases for the authenticated store | \`X-API-Key\` |

The detailed request schemas, response fields, and error contracts should be checked against the current route handlers and DTOs. The API documentation is available in [docs/api/http-api.md](docs/api/http-api.md).

## Security

Security-related behavior implemented in the repository includes:

- Separate administrator and store authentication credentials.
- Administrator key comparison using \`secrets.compare_digest\`.
- Store API credentials stored as SHA-256 hashes rather than plaintext.
- Rejection of revoked credentials and credentials belonging to inactive stores.
- Cryptographically secure confirmation-code generation using Python's \`secrets\` module.
- Keyed HMAC-SHA256 confirmation-code digests.
- Fernet encryption for email payloads persisted in the outbox.
- A local credential vault that encrypts stored store API keys and applies restrictive filesystem permissions to its directory, key file, and database file.

Security configuration still depends on the deployment environment. Secrets must not be committed to Git, included in screenshots, written into logs, or embedded in source code.

These mechanisms do not by themselves constitute a complete production security review. Production deployment also requires protected transport, secure secret provisioning, restricted host access, backups, monitoring, and an operational key-management policy.

## Persistence and transactions

SQLite is the current persistence implementation.

Repositories are separated by responsibility. The Unit of Work coordinates operations that must succeed or fail together. In the purchase workflow, this is important because a single operation may touch purchases, accrual values, bonus ledger entries, client balance projections, and calculation records.

The registration flow also uses transactional coordination for the registration request and email outbox write. The intention is to avoid committing a business operation that requires a confirmation email while silently losing the corresponding outbox record.

SQLite tables are initialized by repository implementations. The repository currently does not provide a centralized migration framework. Review the database documentation before changing the schema or deploying a database upgrade.

Database location:

- Set \`PURCHASES_DATABASE_PATH\` to select an explicit SQLite database file.
- If it is not set, the API and email worker default to \`purchases.db\` in the project root.

Do not point tests or destructive maintenance scripts at a database containing data that must be preserved.

## Email delivery

The email worker uses the following environment settings:

- \`SMTP_HOST\`
- \`SMTP_PORT\`
- \`SMTP_USERNAME\`
- \`SMTP_PASSWORD\`
- \`SMTP_FROM_EMAIL\`
- \`SMTP_SECURITY\` (\`ssl\` or \`starttls\`)
- \`EMAIL_ENCRYPTION_KEY\`

The email encryption key must be a valid Fernet key. Losing or replacing the key can make previously stored encrypted email payloads unreadable.

The worker can be invoked with:

\`\`\`bash
python run_email_worker.py
\`\`\`

This runs one processing pass. For periodic delivery, schedule the command with the process supervisor or scheduler used by the deployment environment. Do not assume that the script remains running between invocations.

## Testing strategy

Run tests from the repository root.

\`\`\`bash
python -m pytest -q
\`\`\`

The test suite is divided by architectural responsibility:

| Test area | Coverage focus |
|---|---|
| Domain | Entity behavior, state transitions, limits, invariants, and calculation rules |
| Application | Use-case orchestration, dependency contracts, idempotency, error handling, and retry decisions |
| Infrastructure | SQLite repositories, Unit of Work, encryption, SMTP adapters, and calculation adapters |
| API | HTTP status codes, authentication, request/response contracts, and dependency wiring |
| Integration | Multi-component workflows, transaction boundaries, rollback, ledger, and outbox processing |
| Root-level tests | Bootstrap functions and command-line tools |

The CI workflow runs Pytest with branch coverage for \`api\`, \`application\`, \`domain\`, and \`infrastructure\`. It enforces a minimum total coverage threshold of 99% using \`--cov-branch\` and \`--cov-fail-under=99\`.

A historical local test run recorded 929 passing tests. Test counts change as the project evolves; run the suite against the current commit rather than relying on an old count.

### Safe test database handling

The CI workflow explicitly removes \`E2E_DATABASE_PATH\` from the test process environment.

Be careful with \`E2E_DATABASE_PATH\`: the end-to-end test can remove an existing database file at the path supplied through that variable. Use a disposable test path only. For ordinary test runs, allow pytest fixtures to create temporary databases.

## Automated quality gate

GitHub Actions runs the workflow defined in \`.github/workflows/quality-gate.yml\` on pushes and pull requests.

The workflow uses Python 3.14 and performs these checks:

1. Compile Python files with \`compileall\`.
2. Run Ruff.
3. Verify formatting with Black.
4. Run Mypy.
5. Run Pyright.
6. Run Bandit security analysis.
7. Run Vulture dead-code analysis.
8. Run Import Linter architecture contracts.
9. Run Pytest with branch coverage and a 99% minimum threshold.

The CI dependency set is pinned in \`requirements-ci.txt\`. The workflow also expects the GitHub Actions secret \`EMAIL_ENCRYPTION_KEY\` to be configured for the job environment.

Useful local commands:

\`\`\`bash
python -m compileall -q .
ruff check .
black --check .
mypy .
pyright .
bandit -r . -x ./tests/,./mutants/ -ll
vulture . vulture_whitelist.py --exclude "mutants"
lint-imports
python -m pytest -q
\`\`\`

The GitHub Actions workflow is the authoritative definition of the checks that are enforced for pushes and pull requests.

## Repository structure

\`\`\`text
.
├── api/                    # FastAPI application, routes, dependencies
├── application/            # Use cases, ports, DTOs, orchestration
├── domain/                 # Domain entities, statuses, business rules
├── infrastructure/         # SQLite, encryption, SMTP, calculators
├── tests/
│   ├── api/
│   ├── application/
│   ├── domain/
│   ├── infrastructure/
│   └── integration/
├── docs/                   # Detailed technical documentation
├── .github/workflows/      # GitHub Actions quality gate
├── bootstrap.py            # Application factories
├── bootstrap_email_worker.py
├── run_email_worker.py
├── config.py               # Decimal calculation constants
├── requirements.txt        # Local environment dependency list
└── requirements-ci.txt     # Pinned CI dependency set
\`\`\`

Additional root-level command-line scripts support store registration, login, credential recovery, credential rotation, and store deletion workflows.

## Configuration

The application reads configuration from environment variables. A local \`.env\` file can be loaded by the application where \`python-dotenv\` is used. The \`.env\` file must remain local and must never be committed.

| Variable | Purpose |
|---|---|
| \`ADMIN_API_KEY\` | Administrator secret for protected store-management endpoints |
| \`PURCHASES_DATABASE_PATH\` | Optional path to the SQLite database |
| \`REGISTRATION_CODE_PEPPER\` | Secret pepper for HMAC-SHA256 confirmation-code digests; at least 32 UTF-8 bytes |
| \`EMAIL_ENCRYPTION_KEY\` | Fernet key used to encrypt email payloads in the outbox |
| \`SMTP_HOST\` | SMTP server hostname |
| \`SMTP_PORT\` | SMTP server port |
| \`SMTP_USERNAME\` | SMTP authentication username |
| \`SMTP_PASSWORD\` | SMTP authentication password |
| \`SMTP_FROM_EMAIL\` | Sender email address |
| \`SMTP_SECURITY\` | SMTP transport mode: \`ssl\` or \`starttls\` |

Use separate secrets for the registration pepper, email encryption key, SMTP password, administrator key, and store credentials. Do not reuse one secret for unrelated purposes.

The repository does not currently include a ready-made \`.env.example\`. Configure values in the local environment or secret manager without placing real credentials in the repository.

## Development setup

### Requirements

- Python 3.14 is the version configured by the current GitHub Actions workflow.
- Git.
- A supported operating system and a Python environment compatible with the pinned dependencies.

### Create a virtual environment

Linux and macOS:

\`\`\`bash
python3.14 -m venv .venv
source .venv/bin/activate
\`\`\`

Windows PowerShell:

\`\`\`powershell
py -3.14 -m venv .venv
.venv\\Scripts\\Activate.ps1
\`\`\`

### Install the CI/development dependency set

\`\`\`bash
python -m pip install --upgrade pip
python -m pip install -r requirements-ci.txt
\`\`\`

The CI dependency file includes the test and quality-check tools as well as the FastAPI dependency set used by the workflow.

**Dependency portability note:** the current \`requirements.txt\` includes a NumPy wheel reference using an absolute path from an Android/Termux build environment. That reference is not portable to a clean Linux, macOS, or Windows machine. Do not assume that \`pip install -r requirements.txt\` will work outside the original build environment. The CI workflow installs \`requirements-ci.txt\`.

### Run the test suite

\`\`\`bash
python -m pytest -q
\`\`\`

For the same branch-coverage policy used by CI:

\`\`\`bash
env -u E2E_DATABASE_PATH python -m pytest -q \\
  --cov=api \\
  --cov=application \\
  --cov=domain \\
  --cov=infrastructure \\
  --cov-branch \\
  --cov-fail-under=99 \\
  --cov-report=term-missing
\`\`\`

The \`env -u\` syntax is for Unix-like shells. On other platforms, make sure \`E2E_DATABASE_PATH\` is unset or points only to a disposable test database.

## Running the HTTP API

The FastAPI application object is located at:

\`\`\`text
api.main:app
\`\`\`

The repository does not currently include an ASGI server dependency or a dedicated HTTP-server launcher script in its dependency files. Install and configure an ASGI server in the runtime environment before serving this application. The exact server command is intentionally not prescribed here because it is not currently part of the repository's declared runtime setup.

Before starting the API, configure at least the database path and administrator secret required by the endpoints you intend to use. Configure registration and email secrets only when using those workflows.

## Operational scripts

The repository contains dedicated command-line entry points, including:

| Script | Purpose |
|---|---|
| \`register_store.py\` | Store registration workflow |
| \`login_store.py\` | Store login workflow |
| \`recover_store_credential.py\` | Credential recovery workflow |
| \`rotate_store_key.py\` | Store API key rotation workflow |
| \`delete_store.py\` | Store deletion workflow |
| \`run_email_worker.py\` | Process one batch of pending email messages |

Review each script's options and required environment before running it. In particular, do not run deletion or recovery operations against a production database without an appropriate backup and an explicit operational procedure.

## Current implementation notes

The following details are intentionally documented to avoid overstating the current state:

- SQLite is the implemented persistence adapter. A separate production database adapter is not included in this repository.
- The current CI workflow is a quality-check workflow; it does not itself deploy the application.
- The email worker processes one batch and exits. A scheduler or process supervisor is required for recurring execution.
- The current root \`requirements.txt\` contains an environment-specific NumPy wheel path. The CI workflow uses \`requirements-ci.txt\`.
- The FastAPI application object exists, but an ASGI server and a dedicated server-start command are not included in the declared dependency setup.
- SQLite schema initialization is implemented in repository code; a centralized database migration framework is not present.
- The NumPy calculation adapter uses \`float64\` intermediates. A separate Decimal implementation exists, but the current bootstrap selects the NumPy adapter.
- No license file is currently present in the repository. Reuse and redistribution terms have therefore not been explicitly declared.

## Technical documentation

The \`docs/\` directory contains more detailed technical material:

- [Documentation index](docs/README.md)
- [HTTP API contracts](docs/api/http-api.md)
- [Application architecture and transactions](docs/architecture/application-and-transactions.md)
- [Domain models](docs/architecture/domain-models.md)
- [Accrual and distribution algorithm](docs/business-logic/accrual-and-distribution.md)
- [Bonus ledger and idempotency](docs/business-logic/ledger-and-idempotency.md)
- [Authentication and security](docs/security/authentication.md)
- [SQLite database model](docs/infrastructure/database.md)
- [Registration and email outbox](docs/infrastructure/registration-and-email.md)
- [Testing strategy](docs/development/testing.md)
- [Quality checks](docs/development/quality-checks.md)
- [Deployment configuration notes](docs/operations/deployment.md)

Some detailed documents contain historical branch-state notes and should be reconciled with the current \`main\` implementation when those areas are next revised. The route and implementation descriptions in this README were checked against the current \`main\` source files.

---

This README describes the repository as inspected on the current \`main\` branch. Update it when API routes, dependencies, security behavior, business rules, or operational procedures change.
