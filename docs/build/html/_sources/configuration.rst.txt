Private configuration
=====================

Copy the blank ``.env.example`` to ``.env`` in the project root, unless a
private file already exists. Fill the values required for your setup.

.. list-table:: Configuration values
   :header-rows: 1
   :widths: 35 65

   * - Variable
     - Purpose
   * - ``DJANGO_SECRET_KEY``
     - Required for native Django and Docker. Generate a new private random value.
   * - ``DB_PASSWORD``
     - Required for native MariaDB. Must match your existing or newly created user.
   * - ``DB_NAME``, ``DB_USER``, ``DB_HOST``, ``DB_PORT``
     - Native database connection details; use the values from the local setup.
   * - ``DOCKER_DB_PASSWORD``
     - Required by Compose; choose it before initializing a new Docker volume.
   * - ``DOCKER_DB_NAME``
     - Optional Docker database name, defaulting to ``news_project``.

Environment variables take precedence over the local file, including empty
values. A blank required secret fails with a configuration error. The loader
reads only the project-root file and does not expand variable references inside
secret values. The settings module contains no signing-key or password default.

For native setup, generate a signing key with:

.. code-block:: powershell

   python -c "import secrets; print(secrets.token_urlsafe(64))"

Store the result privately in ``DJANGO_SECRET_KEY``. Use the actual database
password for ``DB_PASSWORD``. For Docker-only setup, see the README's container
generation command. Native connection fields do not configure the Docker
database; Compose supplies its own internal host and password.

Use single quotes around values containing ``$``, ``#`` or spaces so that
Compose treats them literally too. The generated URL-safe values need no
escaping.

The real ``.env`` and ``.env.*`` files are ignored by Git and excluded from the
Docker build. Only the blank example belongs in the repository. Keep existing Docker volume
credentials when restarting; editing configuration does not change a password
inside MariaDB. This setup remains intended for local development.

.. literalinclude:: ../../.env.example
   :language: ini
   :caption: Blank distributable template

Loader reference
----------------

.. automodule:: news_project.environment
   :members:
