Testing and verification
========================

Run checks
----------

Use the configured virtual environment and MariaDB credentials from the
project root:

.. code-block:: powershell

   python manage.py test
   python -m flake8 news news_project
   python manage.py makemigrations --check --dry-run
   python manage.py showmigrations news

Django uses a separate test database. The README and :doc:`getting_started`
include the grant for its default name, ``test_news_project``. If Django reports
an existing test database, inspect it before permitting recreation.

Focused checks can select a module, for example:

.. code-block:: powershell

   python manage.py test news.test_editor_group
   python manage.py test news.test_email_uniqueness
   python manage.py test news.test_article_publishers

Coverage
--------

.. list-table:: Test modules
   :header-rows: 1
   :widths: 45 55

   * - Module
     - Coverage
   * - :mod:`news.tests`
     - Core API behaviour, registration, reading pages, subscriptions and newsletter CRUD.
   * - :mod:`news.test_api_routes`
     - Required routes, legacy aliases and token-authenticated article CRUD.
   * - :mod:`news.test_article_editing`
     - Ownership, direct editing, publication states and revision feedback.
   * - :mod:`news.test_article_deletion`
     - Protected confirmation and deletion, ownership and related-content preservation.
   * - :mod:`news.test_article_publishers`
     - Assigned, unassigned and independent publisher selection on API writes.
   * - :mod:`news.test_approval`
     - Emails, logging, retries, concurrency and a real local HTTP callback.
   * - :mod:`news.test_protected_access`
     - Guest redirects, role blocks, login-to-Home behaviour and warning banners.
   * - :mod:`news.test_roles`
     - Group permission definitions, role synchronization and administration saves.
   * - :mod:`news.test_subscription_roles`
     - Reader-only subscriptions, target roles, reverse writes and legacy cleanup.
   * - :mod:`news.test_email_uniqueness`
     - Unique index, concurrent registrations, form feedback and migration safety.
   * - :mod:`news.test_editor_group`
     - Editorial grants/revocation, website/API parity and ordinary-user restrictions.

   * - :mod:`news.test_admin_approval`
     - Protected approval metadata, editorial admin actions, batch failures, retries and a real HTTP logging callback.
   * - :mod:`news.test_admin_passwords`
     - Admin account creation, working password hashes, password resets and preserved role/subscription data.
   * - :mod:`news.test_configuration`
     - Required secrets, private-file loading, literal values and environment precedence.
   * - :mod:`news.test_database_readiness`
     - Database query readiness, transient retries, bounded failure and option restoration.

See :doc:`news.tests` for the generated class and method reference.

Last verified baseline
----------------------

On 14 November 2026, the full 208-test suite passed against a separate MariaDB
test database. Code style checks passed and migrations were current. The checks
include positive and negative requests, actual simultaneous registrations,
concurrent approvals, admin password management and real website/admin HTTP
logging callbacks.

The Docker image was also built from its pinned dependencies on 14 November
2026. A separate Compose project initialized a fresh MariaDB database, applied
all migrations and configured role permissions automatically. HTTP checks
verified pending-article privacy, approval through the real internal callback,
subscriber visibility and console email output. Restarting the web container
preserved content; an unavailable database stopped the entrypoint before
migrations or server startup. The temporary project and database were removed
after verification; existing application data was retained.
The private-configuration checks also verified that Compose rejects missing
required secrets, the real ``.env`` is absent from the image and secrets are
supplied through the runtime environment.

Email logic is tested with an in-memory backend; the configured application
backend prints emails to the terminal. An actual inbox demonstration, a
fresh-machine native dependency installation and production load benchmarks
have not been verified.

Check the documentation itself
------------------------------

.. code-block:: powershell

   python -m sphinx -n -W --keep-going -b html -d docs/build/doctrees docs/source docs/build/html

The build checks unresolved project references and treats warnings as errors.
Local HTML links, search assets and generated source pages should remain present
when sharing the whole ``docs/build/html`` directory.
