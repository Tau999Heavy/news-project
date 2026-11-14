# News Project

A Django news application for reading approved articles, curating newsletters
and managing subscriptions to publishers and journalists. Journalists manage
their own content; editors review submissions and manage content across authors.

Article approval generates a subscriber notification and sends an authenticated
HTTP request to this application's own approval-logging API. **Emails currently
print to the server terminal; they are not delivered to real inboxes.**

The project uses Django, Django REST Framework, MariaDB, Django templates, CSS
and a small amount of JavaScript for notification banners and live duplicate-email
checking. This is a local development/capstone setup.

## Contents

- [Roles and features](#roles-and-features)
- [Local setup with MariaDB](#local-setup-with-mariadb)
- [Running with Docker Compose](#running-with-docker-compose)
- [Walk through the application](#walk-through-the-application)
- [REST API](#rest-api)
- [Tests and verification](#tests-and-verification)
- [Documentation and screenshots](#documentation-and-screenshots)
- [Maintenance commands](#maintenance-commands)
- [Troubleshooting](#troubleshooting)
- [Project structure](#project-structure)

## Roles and features

| Feature | Reader | Journalist | Editor |
| --- | --- | --- | --- |
| Read approved articles and newsletters | Yes | Yes | Yes |
| Subscribe to publishers and journalists | Yes | No | No |
| Create articles | No | Yes | No |
| Edit and delete articles | No | Own articles | All articles |
| Review, approve and request revisions | No | No | Yes |
| Create newsletters | No | Yes | Yes |
| Edit and delete newsletters | No | Own newsletters | All newsletters |
| Create publishers and assign staff | No | No | Yes |

Registration offers all three roles, requires a unique email address and assigns
the matching Django group. Duplicate emails are rejected without regard to case;
a live warning appears while a duplicate is entered. Successful website login
always opens Home. Register is hidden after login.

An active account with an additional **Editor** group can also use editorial
features. Its base role still controls subscriptions and API article creation.
Ordinary role accounts are not Django staff accounts. A superuser can use
administration and editorial features, and can create articles on the website;
article creation through the API requires the Journalist role even for a
superuser.

Public website reading pages require no login. API article reads require token
authentication. Pending articles remain hidden from public reading pages and
from the articles included in newsletters.

## Local setup with MariaDB

Use these steps for a native local installation. For containers, skip to
[Running with Docker Compose](#running-with-docker-compose).

The current local environment has been tested with Python 3.14, Django 6.0.6 and
MariaDB 12.3.2. Dependencies are pinned in [requirements.txt](requirements.txt).
Install Python and a running MariaDB server before starting. A clean native
installation on another PC has not been verified; the Docker image has been
built successfully from the pinned dependencies.

If this project is already configured, reuse its virtual environment and database
credentials. Do not recreate an existing database or database user.

### 1. Prepare the Python environment

Open PowerShell in the project folder containing `manage.py`. On a fresh copy:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On an existing installation, activate its environment and skip its creation.
The commands below assume that environment is active. You can also invoke its
Python executable directly, for example
`.\.venv\Scripts\python.exe manage.py runserver`.

### 2. Create the MariaDB database and application user

Open the database client using a MariaDB administrator account:

```powershell
mysql -u root -p
```

Use `mariadb -u root -p` if your installation provides that executable instead.
If neither command is on your PATH, run it from MariaDB's installation `bin`
directory. Enter your MariaDB administrator password when prompted.

For a **new** database and user, run the following SQL. Replace the example
password with your chosen local application password:

```sql
CREATE DATABASE news_project CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'news_app'@'127.0.0.1' IDENTIFIED BY 'replace-with-your-local-password';
GRANT ALL PRIVILEGES ON news_project.* TO 'news_app'@'127.0.0.1';
GRANT ALL PRIVILEGES ON test_news_project.* TO 'news_app'@'127.0.0.1';
EXIT;
```

The second grant allows Django to create and remove its separate test database.
If you choose a different application database name, grant access to its
corresponding `test_<database-name>` database as well.

### 3. Create private configuration

On a fresh copy, create a local configuration file and generate a signing key:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

If `.env` already exists, keep it and edit it instead of copying over it. Put the
generated value in `DJANGO_SECRET_KEY` in `.env`. Set `DB_NAME`, `DB_USER`,
`DB_PASSWORD`, `DB_HOST` and `DB_PORT` to match your MariaDB setup. Use the
database password chosen in the SQL above. For an existing installation, use
its existing credentials. Leave Docker-only values blank if not using Docker.

Django automatically loads the project-root `.env` through `python-dotenv`.
Variables already set in the terminal take precedence. `DJANGO_SECRET_KEY` and
`DB_PASSWORD` must be nonblank; missing values produce a configuration error.
Secret values are not built into [settings.py](news_project/settings.py).

The real `.env` and `.env.*` files are excluded from Git and Docker build context.
Only the blank [.env.example](.env.example) template is intended for the repository.
Keep real configuration private and generate your own values for a new setup.
See [the configuration guide](docs/source/configuration.rst) for details.

The application uses `django.db.backends.mysql` for MariaDB. The old `db.sqlite3`
file, if present, is unused; migrations create the MariaDB schema and do not
import SQLite content.

### 4. Apply migrations and start the server

```powershell
python manage.py migrate
python manage.py setup_roles
python manage.py createsuperuser
python manage.py runserver
```

Open [the application](http://127.0.0.1:8000/) or
[Django administration](http://127.0.0.1:8000/admin/). Use the superuser credentials
you just created for administration. Use **Register** to create ordinary Reader,
Journalist and Editor accounts, each with its own email address.

A new database contains no example accounts, publishers or articles. Set up a
publisher and some content using the walkthrough below. Stop the local server
with **Ctrl+C**.

Migration `0006_unique_user_email` stops if legacy email addresses conflict;
resolve the reported conflicts before retrying. It trims addresses and stores
missing administrative/legacy emails as `NULL`; it never merges or deletes
accounts. Public registration always requires an email.

## Running with Docker Compose

Docker Desktop must be running with its Linux engine available. First prepare
the private configuration. For a fresh copy only:

```powershell
Copy-Item .env.example .env
docker run --rm python:3.14-slim python -c "import secrets; print(secrets.token_urlsafe(64)); print(secrets.token_urlsafe(32))"
```

Put the first generated value in `DJANGO_SECRET_KEY` and use the second as
`DOCKER_DB_PASSWORD` in `.env` for a **new** database volume. If `.env` or a Docker
database already exists, keep the configuration and its existing database
password. Native `DB_*` values can remain blank/unused for a Docker-only setup.
Compose requires the signing key and Docker database password; neither has a
password/key fallback. Then, from the project folder, run:

```powershell
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
```

Open [the Docker application](http://127.0.0.1:8000/). Compose starts a MariaDB 11
container and waits for its health check. The web entrypoint then checks database
queries, applies migrations, configures role permissions and starts Django.
Initialization errors stop startup. `DB_WAIT_TIMEOUT` defaults to 60 seconds.

The web container runs Django and its startup commands as the unprivileged
`newsapp` Linux account (UID/GID 10001). This is separate from the MariaDB
login described below. Application source is read-only to that account.

If port 8000 is occupied, choose another host port before starting:

```powershell
$env:NEWS_WEB_PORT = "8001"
docker compose up --build -d --wait
```

Then browse to `http://127.0.0.1:8001/`. The approval callback remains on port 8000
inside the web container. The web port is published on the local machine only;
the container database does not publish host port 3306, so native MariaDB can
keep running.

### Accounts and persistent data

A new Docker volume starts with a separate empty database. Native MariaDB
accounts and content are not copied into it. Register ordinary accounts through
the website, and create a Docker administrator with:

```powershell
docker compose exec web python manage.py createsuperuser
```

`DOCKER_DB_NAME` optionally overrides the database name (default `news_project`).
The container application connects as `root`, using the required
`DOCKER_DB_PASSWORD`; its value is separate from native `DB_PASSWORD`.
Compose loads `.env` automatically, and terminal environment variables take
precedence. Set credentials before initializing a new volume. Changing them
later does not change credentials or create databases inside an existing volume.
The private file is not copied into the image; Compose supplies the required
values to the running container.

### Logs, code changes and stopping

```powershell
docker compose logs --tail=100 web db
docker compose down
```

The named MariaDB volume retains data between restarts. Use `down` without
`--volumes` to preserve it. Application code is built into the image; after code
changes, run `docker compose up --build -d --wait` again. The Docker setup runs
Django's development server.

## Walk through the application

1. **Create accounts:** use Register for a Reader, Journalist and Editor. Use
   distinct email addresses and log out between roles.
2. **Assign a publisher:** as Editor, choose Create Publisher, enter its details
   and select its editors and journalists. Hold Ctrl when selecting multiple
   people. Staff assignments for existing publishers can be changed in Django
   administration.
3. **Submit an article:** as Journalist, choose Create Article. Select an assigned
   publisher or leave it blank for an independent article. Find the submission
   in My Articles; it starts Pending Review.
4. **Review and publish:** as Editor, open Review Articles. Edit directly,
   request revisions with feedback, or approve. Successful approval creates a
   log receipt and generates notifications for active subscribed readers. With
   no subscribers, approval still creates its log but sends no email.
5. **Create a newsletter:** as Journalist or Editor, choose Create Newsletter
   and select approved articles. The selection is optional. Readers can open
   the newsletter and follow its included article links.
6. **Subscribe and read:** as Reader, use Subscribe on Publishers or Journalists.
   My Subscriptions shows the two separate groups and supports unsubscribing.
   Subscribe before a new approval to demonstrate its notification.

Journalists can directly edit or delete their own articles and newsletters;
editors can manage any author's content. Changed published articles edited by an
ordinary journalist return to review. Editorial edits preserve publication
status. The Revisions Requested link opens the editor's feedback. Deletion on
the website requires confirmation.

### Administration

In **Users**, Add user offers password and confirmation fields plus a news role.
Existing user pages show a read-only password summary; use **Reset password** or
**Set password** for changes. Ordinary profile edits preserve the password.

To approve in administration, open **Articles**, select the desired rows, choose
**Approve selected articles** from the Action menu and click **Go**. This uses
the same notification and logging workflow as the editor page. The Approved
field and delivery metadata on add/edit forms are read-only. A failed item shows
a warning and can be selected again to retry. The action requires admin
article-change permission and editorial access; Editor-group membership alone
does not make an account staff.

### Notifications and approval logging

Website, API and admin approvals call the shared workflow in
[approval.py](news/approval.py). It deduplicates eligible subscriber addresses,
uses BCC, records completed email work and posts the approval event to
`/api/approved/`. An event is recorded once. Repeated approval does not resend
completed notifications; a logging failure remains retryable. Later revisions
start a new approval cycle. Historical approved articles without event metadata
do not generate retrospective notifications.

The console email backend writes messages to the native server terminal, or to
`docker compose logs web` when using Docker. Real inbox delivery remains deferred.
Newsletters are read on the website; newsletter mailing and scheduling are not
implemented.

For a native server on another port, change the callback URL in the same terminal:

```powershell
$env:APPROVAL_API_URL = "http://127.0.0.1:8001/api/approved/"
python manage.py runserver 8001
```

Keep the development server threaded so it can handle its own logging callback.
The callback timeout defaults to five seconds (`APPROVAL_API_TIMEOUT`).

## REST API

All article API requests require token authentication. Register an account first,
then obtain its token. Replace the placeholders with your own credentials:

```powershell
$credentials = @{ username = "your_username"; password = "your_password" } | ConvertTo-Json
$token = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/token/" -Method Post -ContentType "application/json" -Body $credentials
$headers = @{ Authorization = "Token $($token.token)" }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/articles/" -Headers $headers
```

Use the correct host port if your server runs elsewhere.

| Method | Route | Access and behaviour |
| --- | --- | --- |
| POST | `/api/token/` | Valid credentials; returns an authentication token |
| GET | `/api/articles/` | Authenticated accounts; approved articles only |
| GET | `/api/articles/subscribed/` | Reader; approved content from subscribed sources |
| GET | `/api/articles/<id>/` | Authenticated accounts; approved article only |
| POST | `/api/articles/` | Journalist; create a pending article |
| PUT / PATCH | `/api/articles/<id>/` | Owning journalist or editorial access; update |
| DELETE | `/api/articles/<id>/` | Owning journalist or editorial access; delete |
| POST | `/api/articles/<id>/approve/` | Editorial access; approve through the shared workflow |
| POST | `/api/approved/` | Editorial token; validate and record the current approval event |

For example, a journalist can create an independent article with this JSON body:

```json
{
  "title": "Community news",
  "content": "Full article content.",
  "publisher": null
}
```

If supplied, the publisher must list the creating journalist. Unknown or
unassigned publisher IDs return HTTP 400. Author and approval fields cannot be
set through article request data. Readers cannot create, edit or delete articles.

The legacy routes `POST /api/articles/create/` and
`GET / PUT / PATCH / DELETE /api/articles/<id>/manage/` remain available. The
management route allows owners and editorial users to read pending content;
canonical detail reads hide it. All write routes use the same ownership and
approval rules. See the [API guide](docs/source/api.rst) for payloads, response
codes and validation details. User, Newsletter and Publisher serializers exist,
but separate CRUD API routes for those models are not exposed.

## Tests and verification

From an active environment with private configuration prepared:

```powershell
python manage.py test
python -m flake8 news news_project docs/source/conf.py
python manage.py makemigrations --check --dry-run
python -m pip check
```

Django uses a separate test database, normally `test_news_project`. The native
setup grants above allow it to be created and removed. If an existing test
database is reported, inspect it before permitting recreation.

The latest full run on **14 November 2026 passed all 208 tests**. Coverage includes
positive and negative website/API requests, ownership and roles, newsletter CRUD,
subscription isolation, duplicate and simultaneous registrations, migration
safety, admin passwords, admin approval, retry behaviour and real HTTP callbacks.
Private configuration tests cover required secrets, environment precedence and
local-file loading. Style and migration checks also passed.

A separate temporary Docker project verified a fresh dependency build, automatic
migrations and roles, reading/privacy, subscriptions, approval logging, console
email output, persistence after restart and startup failure when the database is
unavailable. The test containers and database volume were removed afterwards.
The native application data was preserved.

See [the testing guide](docs/source/testing.rst) for coverage and verification
limits. A fresh native installation on a different PC, real inbox delivery and
production load testing have not been verified.

## Documentation and screenshots

- [Planning and requirements](planning/News_Project_Requirements_and_Design.pdf):
  requirements, normalized database design, roles, UI/UX, API and verification.
- [Entity relationship diagram](planning/relationship_diagram.pdf).
- [Approval sequence diagram](planning/article_approval_sequence.pdf).
- [Screenshot index](screenshots/README.md): 29 images with account, route and
  capture notes, plus a [checksum manifest](screenshots/capture_manifest.json).
- [Sphinx source guides](docs/source/index.rst) and generated HTML in
  `docs/build/html/`.

Build the HTML documentation from the project folder:

```powershell
python -m sphinx -n -W --keep-going -b html -d docs/build/doctrees docs/source docs/build/html
```

For full search support, preview it in another terminal:

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory docs/build/html
```

Open [the local documentation](http://127.0.0.1:8765/). Stop the preview server with
Ctrl+C. Opening `docs/build/html/index.html` directly supports reading, but browser
file restrictions can block search snippets. Share the entire generated HTML
folder so styles, navigation and source links remain available.

## Maintenance commands

| Command | Purpose |
| --- | --- |
| `python manage.py setup_roles` | Configure group permissions and reconcile base-role groups while preserving explicit extra Editor grants |
| `python manage.py cleanup_subscriptions` | Remove legacy links owned by non-readers or pointing to non-journalists |
| `python manage.py wait_for_db --timeout 60` | Wait for the configured database to accept queries; used by Docker startup |

Normal account saves synchronize role groups. **Fixtures use raw saves and skip
that signal.** After loading fixtures, run `setup_roles` and, when needed,
`cleanup_subscriptions`. Bulk role updates also bypass the normal save signal.
No subscriptions are represented by an empty many-to-many relationship, rather
than a literal `None`. Role changes preserve authored content while removing
invalid subscription links.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Missing-secret configuration error | Fill the required value in `.env` or the environment; check for an empty environment override |
| Database connection/access error | MariaDB is running, the selected environment is active, and `DB_*` values match the database/user/grants |
| Empty pages on a fresh setup | Register accounts, create a publisher and submit/approve content; example data is not automatically loaded |
| Article cannot be opened | Public reading requires approval; use My Articles or Review Articles for pending submissions |
| Approval reports a logging failure | The server is running and `APPROVAL_API_URL` uses its native port; keep the server threaded, then retry approval |
| No email appears | There must be an active subscribed reader with an email before approval; inspect the terminal or Docker web logs |
| Docker cannot start | Docker Desktop's Linux engine must work before Compose can run; check Desktop and `docker compose logs --tail=100 web db` |

For Desktop-level failures, see
[Docker's troubleshooting guide](https://docs.docker.com/desktop/troubleshoot-and-support/troubleshoot/).

## Project structure

| Path | Contents |
| --- | --- |
| `news/` | Models, forms, web/API views, permissions, approval logic, templates, static assets, migrations and Python tests |
| `news_project/` | Django settings, root routes and server configuration |
| `planning/` | Requirements and design PDFs |
| `screenshots/` | Captures, screenshot index and checksum manifest |
| `docs/source/` | Sphinx guides and generated module-reference configuration |
| `docs/build/html/` | Complete generated HTML documentation |
| `Dockerfile`, `docker-compose.yml`, `entrypoint.sh` | Development container build and startup |
| `requirements.txt` | Pinned Python dependencies |
| `.env.example` | Blank configuration template; the real `.env` stays private |

Optional future work includes delivery to real email inboxes, scheduled
newsletters, rich text editing and search.
