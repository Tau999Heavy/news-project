News Project documentation
==========================

A Django and Django REST Framework news application using MariaDB. Readers
open approved articles and newsletters and manage subscriptions. Journalists
manage their own content; editorial users review, approve, request revisions
and manage content across authors.

These guides describe the current implementation, including Editor-group
access, database-enforced email uniqueness and the internal approval API.

.. note::

   Approval emails currently use Django's console backend. Messages appear in
   the development server terminal; delivery to real inboxes is not configured.

.. toctree::
   :maxdepth: 2
   :caption: Guides

   getting_started
   configuration
   workflows
   api
   testing

.. toctree::
   :maxdepth: 2
   :caption: Developer reference

   modules

Use the Python module reference for implementation details and source links.
The planning PDF is in ``planning/News_Project_Requirements_and_Design.pdf``
in the project directory.

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
