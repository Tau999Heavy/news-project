Setup and maintenance command reference
=======================================

Run commands with ``python manage.py <command>`` from the project root.

news.management.commands.setup_roles
------------------------------------

Configure group permissions and synchronize existing base-role groups, preserving explicit additional Editor-group grants.

.. automodule:: news.management.commands.setup_roles
   :members:
   :show-inheritance:

news.management.commands.cleanup_subscriptions
----------------------------------------------

Remove links owned by non-readers and journalist subscriptions targeting non-journalists after imports or bulk changes. Valid links are preserved.

.. automodule:: news.management.commands.cleanup_subscriptions
   :members:
   :show-inheritance:


news.management.commands.wait_for_db
------------------------------------

Retry transient database connection and query failures before container startup,
with configurable ``--timeout`` and ``--interval`` values. A timeout exits with
an error so migrations and the server are not started against an unavailable database.

.. automodule:: news.management.commands.wait_for_db
   :members:
   :show-inheritance:
