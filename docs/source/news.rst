Application reference
=====================

The application is organized into focused modules. External framework base
classes are displayed as literal names; project classes retain cross-links.

.. toctree::
   :maxdepth: 2

   news.management
   news.migrations

news.admin
----------

Django administration forms and post-save group synchronization.

.. automodule:: news.admin
   :members:
   :show-inheritance:

news.api_urls
-------------

REST API URL declarations; see the human-readable :doc:`api` guide.

.. automodule:: news.api_urls
   :members:
   :show-inheritance:

news.api_views
--------------

Authenticated article CRUD, subscribed feeds, approval and logging views.

.. automodule:: news.api_views
   :members:
   :show-inheritance:

news.approval
-------------

Shared approval delivery, deduplicated notifications and internal HTTP logging.

.. automodule:: news.approval
   :members:
   :show-inheritance:

news.apps
---------

Application initialization and signal registration.

.. automodule:: news.apps
   :members:
   :show-inheritance:

news.forms
----------

Registration, publisher, article, feedback, newsletter and administration forms.

.. automodule:: news.forms
   :members:
   :show-inheritance:

news.models
-----------

Database entities, ownership helpers and the shared editorial-access property.

.. automodule:: news.models
   :members:
   :show-inheritance:

news.permissions
----------------

DRF role, Editor-group and ownership permissions.

.. automodule:: news.permissions
   :members:
   :show-inheritance:

news.permissions_setup
----------------------

Group permission definitions and base-role membership synchronization.

.. automodule:: news.permissions_setup
   :members:
   :show-inheritance:

news.serializers
----------------

Model representations, publisher membership checks and logging validation.

.. automodule:: news.serializers
   :members:
   :show-inheritance:

news.signals
------------

Role-change tracking, group synchronization and related-manager validation.

.. automodule:: news.signals
   :members:
   :show-inheritance:

news.subscriptions
------------------

Forward/reverse subscription validation and invalid-link cleanup.

.. automodule:: news.subscriptions
   :members:
   :show-inheritance:

news.urls
---------

Website URL declarations.

.. automodule:: news.urls
   :members:
   :show-inheritance:

news.views
----------

Reading pages, authentication, subscriptions and editorial website views.

.. automodule:: news.views
   :members:
   :show-inheritance:

