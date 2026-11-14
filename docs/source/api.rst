REST API guide
==============

Authentication
--------------

The API uses DRF TokenAuthentication. All article reads require authentication,
including the approved article list. Obtain a token using a registered account:

.. code-block:: http

   POST /api/token/ HTTP/1.1
   Host: 127.0.0.1:8000
   Content-Type: application/json

   {"username": "your_username", "password": "your_password"}

Subsequent requests send:

.. code-block:: text

   Authorization: Token <your-token>

Required endpoints
------------------

.. list-table:: Article and authentication routes
   :header-rows: 1
   :widths: 14 41 45

   * - Method
     - Route
     - Access and behaviour
   * - POST
     - ``/api/token/``
     - Valid credentials; returns a token.
   * - GET
     - ``/api/articles/``
     - Authenticated users; approved articles only.
   * - GET
     - ``/api/articles/subscribed/``
     - Reader role; approved articles from subscribed publishers or journalists.
   * - GET
     - ``/api/articles/<id>/``
     - Authenticated users; approved article only.
   * - POST
     - ``/api/articles/``
     - Journalist role; creates a pending article (201).
   * - PUT / PATCH
     - ``/api/articles/<id>/``
     - Owning journalist or editorial access; updates the article (200).
   * - DELETE
     - ``/api/articles/<id>/``
     - Owning journalist or editorial access; deletes the article (204).
   * - POST
     - ``/api/articles/<id>/approve/``
     - Editorial access; shared approval workflow.
   * - POST
     - ``/api/approved/``
     - Editorial token; validate and log the current approval event.

Editorial access means the Editor role, Editor group or active administrator.
Readers with an extra Editor group may use editorial actions but do not gain
article creation merely from that group. API creation requires the Journalist
role, including for administrators.

Legacy aliases and draft access
-------------------------------

``POST /api/articles/create/`` remains a creation alias.
``/api/articles/<id>/manage/`` supports GET, PUT, PATCH and DELETE for an owning
journalist or editorial user, including access to drafts. Canonical public
read URLs hide drafts, even for editorial users. All write aliases share the
same ownership, publisher validation and approval rules.

Article validation
------------------

Title and content are required. The authenticated journalist becomes author.
The article serializer exposes author, created_at, approved and editor_feedback
as read-only fields; the dedicated editorial workflows control approval and
feedback.

.. code-block:: http

   POST /api/articles/ HTTP/1.1
   Host: 127.0.0.1:8000
   Authorization: Token <your-token>
   Content-Type: application/json

   {
     "title": "Community news",
     "content": "Full article content.",
     "publisher": null
   }

Set publisher to ``null`` or omit it on creation for independent publication.
A selected publisher must list the journalist. An unassigned or unknown
publisher returns a 400 field error without saving changes. A journalist with
extra Editor access still needs publisher membership when creating an article;
editorial updates may manage publishers across authors. Omitting publisher on
update preserves the existing link, including after an author leaves it.

Changed published content edited by an ordinary journalist becomes pending.
Editorial edits preserve authorship and current approval status. Rejected
updates preserve the existing content and approval tracking.

Internal approval logging
-------------------------

The shared approval routine obtains or reuses the editor's token and performs
an HTTP POST outside the article lock:

.. code-block:: http

   POST /api/approved/ HTTP/1.1
   Host: 127.0.0.1:8000
   Authorization: Token <editor-token>
   Content-Type: application/json

   {
     "article_id": 1,
     "approval_event_id": "5acb00b5-4350-4506-98f8-b54f08bc6535"
   }

The event identifier must be the current approved article's identifier. A new
receipt returns 201; a repeated receipt returns 200. The example UUID is
illustrative, not an event that can be submitted for an arbitrary article.

.. list-table:: Error responses
   :header-rows: 1
   :widths: 18 82

   * - Status
     - Meaning
   * - 400
     - Invalid fields, publisher selection or logging payload.
   * - 401
     - Missing or invalid authentication.
   * - 403
     - Disallowed role, missing editorial access or wrong article owner.
   * - 404
     - Missing article or a pending article on a canonical read URL.
   * - 409
     - A stale approval event or an event for an unapproved article.
   * - 503
     - Article approval could not complete email delivery or logging; retry is available.

Serializers and API scope
-------------------------

:class:`news.serializers.ArticleSerializer`,
:class:`news.serializers.UserSerializer`,
:class:`news.serializers.NewsletterSerializer` and
:class:`news.serializers.PublisherSerializer` represent their respective models.
:class:`news.serializers.ApprovalLogRequestSerializer` validates article and
event identifiers.

There are no separate newsletter, user or publisher CRUD API routes at present.
The presence of serializers does not imply those endpoints exist.
