Migration reference
===================

Apply migrations with ``python manage.py migrate``. These operations create
or update the MariaDB schema; they do not import records from SQLite.

* ``0001`` creates the custom user model.
* ``0002`` adds publishers, articles, newsletters and approval logs.
* ``0003`` adds reader subscription relationships.
* ``0004`` adds article revision feedback.
* ``0005`` adds approval-event and email-delivery tracking.
* ``0006`` validates existing addresses, normalizes optional emails and adds
  case-insensitive email uniqueness without merging or deleting users.

news.migrations.0001_initial
----------------------------

.. automodule:: news.migrations.0001_initial
   :members:
   :show-inheritance:

news.migrations.0002_article_approvedarticlelog_newsletter_publisher_and_more
-----------------------------------------------------------------------------

.. automodule:: news.migrations.0002_article_approvedarticlelog_newsletter_publisher_and_more
   :members:
   :show-inheritance:

news.migrations.0003_customuser_subscribed_journalists_and_more
---------------------------------------------------------------

.. automodule:: news.migrations.0003_customuser_subscribed_journalists_and_more
   :members:
   :show-inheritance:

news.migrations.0004_article_editor_feedback
--------------------------------------------

.. automodule:: news.migrations.0004_article_editor_feedback
   :members:
   :show-inheritance:

news.migrations.0005_approval_delivery_tracking
-----------------------------------------------

.. automodule:: news.migrations.0005_approval_delivery_tracking
   :members:
   :show-inheritance:

news.migrations.0006_unique_user_email
--------------------------------------

.. automodule:: news.migrations.0006_unique_user_email
   :members:
   :show-inheritance:

