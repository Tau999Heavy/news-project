# Application screenshots

These 29 full-page screenshots were captured on **13 November 2026** from
the local application, using a 1440 x 1000 browser viewport. Full-page image
heights vary with the page content. Account names below identify the role
used for each capture; they are not supplied login credentials.

The [capture manifest](capture_manifest.json) records routes, dimensions, file
sizes and SHA-256 checksums for every PNG. All files match the original saved
captures. No screenshot image was edited during documentation cleanup.

| Screenshot | Account | Route | What it shows |
| --- | --- | --- | --- |
| [home_dashboard.png](home_dashboard.png) | Guest | `/` | Public home page and spaced Project Features section. |
| [login.png](login.png) | Guest | `/login/` | Login form and signed-out navigation. |
| [register.png](register.png) | Guest | `/register/` | Registration form with Reader selected; Reader, Journalist and Editor choices are available. |
| [register_duplicate_email.png](register_duplicate_email.png) | Guest | `/register/` | Persistent duplicate-email warning and disabled Register button; no account submitted. |
| [login_warning.png](login_warning.png) | Guest | `/login/` | Invalid login feedback displayed in the yellow warning banner. |
| [reader_home.png](reader_home.png) | reader_final | `/` | Reader navigation with My Subscriptions; no Register link. |
| [articles.png](articles.png) | reader_final | `/articles/` | Approved article list with reading links. |
| [article_detail.png](article_detail.png) | reader_final | `/articles/5/` | Full approved Cape Town Tourism Growth article. |
| [newsletters.png](newsletters.png) | reader_final | `/newsletters/` | Newsletter list with reading links and approved article count. |
| [newsletter_detail.png](newsletter_detail.png) | reader_final | `/newsletters/1/` | Weekly Cape Bulletin with included approved article links. |
| [publishers.png](publishers.png) | reader_final | `/publishers/` | Publisher listings and reader subscription controls. |
| [journalists.png](journalists.png) | reader_final | `/journalists/` | Journalist listings and reader subscription controls. |
| [my_subscriptions.png](my_subscriptions.png) | reader_final | `/subscriptions/` | Separate subscribed publisher and journalist cards with active counts. |
| [journalist_home.png](journalist_home.png) | journalist_test | `/` | Journalist navigation with article and newsletter creation. |
| [create_article.png](create_article.png) | journalist_test | `/articles/create/` | Article creation with an unsaved sample draft and an assigned publisher. |
| [create_newsletter.png](create_newsletter.png) | journalist_test | `/newsletters/create/` | Newsletter creation with two approved articles selected; draft not submitted. |
| [edit_article.png](edit_article.png) | journalist_test | `/articles/update/5/` | Direct editing of an owned published article, including the reapproval notice. |
| [edit_newsletter.png](edit_newsletter.png) | journalist_test | `/newsletters/update/1/` | Journalist editing an owned newsletter and its article selection. |
| [delete_article.png](delete_article.png) | journalist_test | `/articles/delete/5/` | Article deletion confirmation; no deletion submitted. |
| [delete_newsletter.png](delete_newsletter.png) | journalist_test | `/newsletters/delete/1/` | Newsletter deletion confirmation; no deletion submitted. |
| [my_articles.png](my_articles.png) | journalist1 | `/my-articles/` | My Articles showing current approved and pending-review states. |
| [pending_article_edit.png](pending_article_edit.png) | journalist1 | `/articles/update/19/` | Direct editing of the pending article test3 without a revision request. |
| [editor_home.png](editor_home.png) | editor1 | `/` | Editor navigation with publisher creation, newsletter creation and review. |
| [editor_review.png](editor_review.png) | editor1 | `/articles/review/` | Pending article with Edit Article, Approve and Request Revisions controls. |
| [editor_edit_article.png](editor_edit_article.png) | editor1 | `/articles/update/5/` | Editor directly editing another author's approved article. |
| [editor_edit_newsletter.png](editor_edit_newsletter.png) | editor1 | `/newsletters/update/1/` | Editor directly editing another author's newsletter. |
| [create_publisher.png](create_publisher.png) | editor1 | `/publishers/create/` | Publisher creation with staff selected; sample publisher not submitted. |
| [request_revisions.png](request_revisions.png) | editor1 | `/articles/revision/19/` | Revision request form with unsaved example feedback; article state unchanged. |
| [admin_panel.png](admin_panel.png) | admin | `/admin/` | Django administration overview for the registered application models. |

## Capture notes

- Each account used a separate browser context. Captures cover signed-out,
  Reader, Journalist, Editor and administrator views.
- Sample article/newsletter drafts, publisher staff selections and revision
  feedback were left unsaved. Delete screenshots show confirmation pages;
  the deletions were not submitted.
- The duplicate-email example was not submitted as a registration. Login
  and logout requests were used to switch the capture account.
- Existing article, newsletter, publisher and subscription content was
  preserved. Screenshots are illustrative evidence, not a sample-data fixture.
- The admin overview predates the later admin password-management and
  approval-action changes on the same day. It remains an overview of the
  registered models; use the current [README](../README.md#administration)
  for those workflows.
