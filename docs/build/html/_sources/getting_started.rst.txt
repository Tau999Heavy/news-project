Local setup and documentation builds
====================================

Prerequisites
-------------

Install a Python version compatible with the pinned Django release and a
running MariaDB server. The current project environment uses Python 3.14.
Run the following commands from the directory containing ``manage.py``.
If the project is already configured, use its existing virtual environment
and database credentials.

.. code-block:: powershell

   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt

Create a MariaDB database
-------------------------

Open the MariaDB client with an administrator account:

.. code-block:: powershell

   mysql -u root -p

Use ``mariadb -u root -p`` if the installation provides that executable instead.
If the project is already configured, reuse its database and user rather
than repeating the creation commands.
The following SQL assumes a new local database and application user. Replace
the example password with your chosen password.

.. code-block:: sql

   CREATE DATABASE news_project
     CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'news_app'@'127.0.0.1'
     IDENTIFIED BY 'replace-with-your-local-password';
   GRANT ALL PRIVILEGES ON news_project.* TO 'news_app'@'127.0.0.1';
   GRANT ALL PRIVILEGES ON test_news_project.* TO 'news_app'@'127.0.0.1';
   EXIT;

The test-database grant allows Django to create and remove its separate test
database. Application data is stored in MariaDB, not the legacy SQLite file.
Migrations create the schema; they do not copy data from SQLite.

Configure credentials and start Django
--------------------------------------

Create private configuration on a fresh copy:

.. code-block:: powershell

   Copy-Item .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(64))"

Keep an existing ``.env`` rather than overwriting it. Put the generated key in
``DJANGO_SECRET_KEY`` and set ``DB_NAME``, ``DB_USER``, ``DB_PASSWORD``,
``DB_HOST`` and ``DB_PORT`` to match MariaDB. The password must match the
database user created above. Docker-only values may remain blank for native use.

Django loads the project-root private file automatically; existing environment
variables take precedence. The signing key and native database password are
required and have no source-code fallback. See :doc:`configuration`.

.. code-block:: powershell

   python manage.py migrate
   python manage.py setup_roles
   python manage.py createsuperuser
   python manage.py runserver

Open ``http://127.0.0.1:8000/`` for the website or
``http://127.0.0.1:8000/admin/`` for Django administration. Create ordinary
Reader, Journalist and Editor accounts through Register. A superuser can use
administration; ordinary roles are not automatically staff accounts.

The internal approval callback defaults to
``http://127.0.0.1:8000/api/approved/``. Set ``APPROVAL_API_URL`` if using
another port. Keep the development server threaded so it can handle its own
HTTP callback. ``APPROVAL_API_TIMEOUT`` defaults to five seconds.

Manage account passwords in administration
------------------------------------------

An administrator can open ``/admin/``, select Users and choose Add user.
Enter the username, password and matching confirmation, then choose the news
account role and optional email. Django validates and hashes the password.
After saving, the user-edit page also offers groups and reader subscriptions.

For an existing account, the Password section displays a read-only summary.
Select **Reset password** (or **Set password** for an account with password
login disabled), enter and confirm the new password, then save. Ordinary
profile or role edits preserve the existing password hash. Role-group and
subscription validation still apply to account changes.

Role setup and legacy data
--------------------------

``setup_roles`` configures group permissions and synchronizes base-role
memberships, preserving explicit additional Editor-group grants.
``cleanup_subscriptions`` removes subscriptions owned by non-readers and
journalist subscriptions targeting non-journalists. Run it after legacy
imports or bulk role updates that bypass model signals.

Fixtures use raw saves and skip the role signal. After loading fixtures,
run ``setup_roles`` and, when needed, ``cleanup_subscriptions`` explicitly.

Migration ``0005`` adds approval event tracking. Migration ``0006`` adds a
case-insensitive email unique index and normalizes missing emails to ``NULL``.
It stops if existing email addresses conflict; resolve those conflicts before
retrying. It never merges or deletes accounts.

Run with Docker Compose
-----------------------

Start Docker Desktop with its Linux engine running. Prepare ``.env`` from
the blank example if it does not already exist. Set ``DJANGO_SECRET_KEY`` and
``DOCKER_DB_PASSWORD``; both are required. The README includes a key/password
generation command that uses a temporary Python container and needs no host
Python installation. Existing database volumes require their existing password.
From the project root:

.. code-block:: powershell

   docker compose config --quiet
   docker compose up --build -d --wait
   docker compose ps

Compose waits for MariaDB health. The web entrypoint then checks a database
query, applies migrations and runs ``setup_roles`` before starting Django.
``DB_WAIT_TIMEOUT`` defaults to 60 seconds. Initialization errors stop startup;
inspect ``docker compose logs --tail=100 web db`` for details.

Open ``http://127.0.0.1:8000/``. If that host port is occupied, set
``$env:NEWS_WEB_PORT = "8001"`` before starting, then browse to port 8001.
The approval callback remains on port 8000 inside the container. MariaDB uses
the private Docker network and does not occupy your host's database port.

A new Docker volume has a separate, empty database. Register ordinary accounts
through the website. Create an administrator with:

.. code-block:: powershell

   docker compose exec web python manage.py createsuperuser

``DOCKER_DB_NAME`` optionally overrides the database name. Compose loads
``.env`` and supplies secrets to the container environment; the private file is
excluded from the image. The Docker password has no built-in fallback. Setting
a new password does not alter one inside an existing database volume.
Native database accounts and content are not copied into Docker.

After code changes, rebuild with ``docker compose up --build -d --wait``.
Stop with ``docker compose down`` without ``--volumes`` to retain database data.
See the README for the complete Docker setup instructions.

Build and read this documentation
---------------------------------

Sphinx and the Read the Docs theme are included in ``requirements.txt``.
Run from the project root:

.. code-block:: powershell

   python -m sphinx -n -W --keep-going -b html -d docs/build/doctrees docs/source docs/build/html

For full search support, preview the generated files over HTTP. In a separate
terminal, run:

.. code-block:: powershell

   python -m http.server 8765 --bind 127.0.0.1 --directory docs/build/html

Open ``http://127.0.0.1:8765/``. This static documentation server is separate
from Django's development server on port 8000. Stop it with Ctrl+C when done.
Opening ``docs/build/html/index.html`` directly supports reading and navigation,
but browser file-origin restrictions can block fetched search-result snippets.

The build treats warnings as errors and checks unresolved project references.
Framework base-class names remain visible as literal text, so builds do not
require external Django or DRF documentation inventories.

Only the guides and reference sources need editing; regenerate the HTML
after changes. Add ``-E -a`` to reread all documentation sources. When
changing source-link configuration, also clear the generated ``_modules`` HTML
pages before rebuilding; Sphinx otherwise reuses newer source-view pages.

Verification limits
-------------------

The native local environment and migrations are verified. Docker image building,
fresh-database startup, approval callbacks, restart persistence and unavailable-
database startup failure are also verified in an isolated Compose project; see
:doc:`testing`. A fresh-machine native dependency installation has not been
verified. Approval notifications use the console email backend; SMTP delivery
is deferred.
