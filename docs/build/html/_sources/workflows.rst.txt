Roles and application workflows
===============================

Permissions
-----------

The following table describes ordinary base roles. An explicit Editor-group
grant adds editorial capabilities to a Reader or Journalist.

.. list-table:: Base-role permissions
   :header-rows: 1
   :widths: 42 18 20 20

   * - Action
     - Reader
     - Journalist
     - Editor
   * - Read approved articles and newsletters
     - Yes
     - Yes
     - Yes
   * - Manage subscriptions
     - Yes
     - No
     - No
   * - Create articles
     - No
     - Yes
     - No
   * - Edit or delete articles
     - No
     - Own articles
     - All articles
   * - Review, approve or request revisions
     - No
     - No
     - Yes
   * - Create newsletters
     - No
     - Yes
     - Yes
   * - Edit or delete newsletters
     - No
     - Own newsletters
     - All newsletters
   * - Create publishers and assign staff
     - No
     - No
     - Yes

Active users with the Editor role, Editor-group membership or superuser
status pass :attr:`news.models.CustomUser.has_editor_access`. This shared
check controls navigation, review, approval, revisions, content management
and publisher creation on the website and API.

Administrators can grant or revoke additional Editor access through a user's
Groups field. The grant survives ordinary saves and ``setup_roles``; removing
it revokes the extra access. Changing away from the Editor role removes its
automatically assigned Editor group. The group does not grant staff or
superuser status, and base-role subscription rules still apply.

Superusers have website editorial and article-creation access. API article
creation still requires the Journalist role, including for administrators.

Registration and login
----------------------

Register offers all three roles and requires an unused email. The live email
check shows a persistent warning while an address is duplicated. Server-side
validation and the case-insensitive database unique index also protect
registration, including competing requests. Duplicate failures keep the
submitted form fields and display the same warning banner.

Missing administrative or legacy emails are stored as ``NULL``. Public
registration always requires an email.

Every successful website login opens Home, even when the login URL contains
a ``next`` parameter. Direct restricted visits after login remain protected.
Authenticated users do not see Register and cannot reopen its form. Invalid
login details appear in the warning banner; logout uses POST.

Reading and subscriptions
-------------------------

Article titles open full approved content. A public detail URL for a pending
article returns 404. Newsletter titles open descriptions and included approved
article links; pending articles are excluded even when an old membership exists.

Readers manage subscriptions on Publishers and Journalists. My Subscriptions,
at ``/subscriptions/``, displays separate publisher and journalist cards with
counts, browse links and unsubscribe controls. Only the current reader's data
is shown or changed. Subscription writes require POST and CSRF.

Related-manager validation rejects non-reader subscribers in both directions
and requires Journalist-role targets. Saving a role change removes invalid
outgoing subscriptions and links to accounts that are no longer journalists.
Valid subscriptions and authored content are preserved.

Articles, newsletters and publishers
------------------------------------

Journalists create independent articles or select an assigned publisher.
My Articles shows Approved, Pending Review and Revisions Requested. Direct
editing and deletion are available at every article stage for the owner.
A changed published article edited by an ordinary journalist returns to
review and disappears from public article and newsletter reading pages.
An unchanged save preserves its publication state.

Editorial edits preserve the original author and current approval status.
Request Revisions stores feedback that the journalist can open from the
linked status label. Explicit resubmission clears the feedback and returns
the article to the pending queue.

Journalists and editorial users create newsletters. Journalists manage only
their own; editorial users can edit or delete any newsletter. Article choices
accept approved articles only and are optional in the current form. There is
no separate newsletter approval flag. Deleting a newsletter preserves articles;
deleting an article removes its newsletter links and preserves the newsletters.
Website deletion uses a confirmation page and POST.

Editorial users create publishers and assign multiple editors and journalists
in the creation form. Publisher relationships can also be maintained through
Django administration. Editor-group members are eligible editor choices.

Approval, notification and logging
----------------------------------

Website, API and Django administration approval call
:func:`news.approval.approve_article`:

#. Authorize the editorial user and lock the article.
#. Create or reuse the approval event and mark the article approved.
#. Generate an email for active readers following the author or publisher.
#. Record completed email work and release the article lock.
#. POST an authenticated event receipt to ``/api/approved/`` using ``requests``.
#. Validate that the event is still current, finalize approval and clear feedback.

Recipient addresses are deduplicated and placed in BCC. The current console
backend prints messages in the server terminal; real inbox delivery is not
configured. Newsletters are read on the website; a newsletter mailing or
scheduling service is not implemented.

A notification or logging failure returns the article to review with a retry
message. Repeated approval requests reuse completed work and do not duplicate
log receipts. A later revision or journalist edit starts a new approval event.
Historical approved articles without event metadata do not send retrospective
notifications when approved again.

Django administration approval
-------------------------------

Open Articles in administration, select the desired rows, choose **Approve
selected articles** from the Action menu and select **Go**. The action requires
admin article-change permission and application editorial access. An Editor role
or Editor-group membership does not grant staff access by itself.

Each selected article reports success or a warning. Failed items remain pending
and can be selected again to retry. Retrying completed work does not resend email
or create a duplicate receipt. Other selected articles can complete when one item
fails. Historical approved articles do not generate retrospective notifications.

The Approved field and delivery metadata are read-only on the add/edit forms.
Ordinary editorial edits preserve publication status. Editing the content or
source of a pending attempt clears its delivery tracking so the revised version
receives a new notification when approved. Use the website Request Revisions
workflow to return published content for revision.
