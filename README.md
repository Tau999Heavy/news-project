# News Project

A Django-based news publishing platform that enables readers to access approved
articles and newsletters created by journalists and managed through an editorial
approval workflow. The application demonstrates role-based access control,
subscription management, REST API development, MariaDB integration, automated
testing, and email notifications.

The project was developed as a software engineering capstone and focuses on
clean architecture, secure role management, maintainable workflows, and
professional software engineering practices.

---

# Features

## Reader

- View approved articles.
- View newsletters.
- Subscribe to publishers.
- Subscribe to journalists.
- Access subscribed content through the REST API.

## Journalist

- Create new articles.
- View personal article dashboard.
- Edit articles when revisions are requested.
- Delete personal pending articles.
- Resubmit revised articles for editorial review.

## Editor

- Review submitted articles.
- Approve articles.
- Request article revisions.
- Delete pending articles.
- Create publishers.
- Create newsletters.
- Manage editorial workflow.

## Administrator

- Full Django administration interface.
- Complete system access.
- Delete approved articles.
- User and permission management.

---

# Editorial Workflow

The project implements a complete editorial publishing workflow rather than
simple CRUD operations.

```text
Journalist
      │
Create Article
      │
      ▼
Pending Review
      │
      ▼
Editor Review
      │
 ┌────┴───────────────┐
 │                    │
 ▼                    ▼
Approve        Request Revisions
 │                    │
 ▼                    ▼
Published     Journalist Updates
                      │
                      ▼
            Resubmit for Review
                      │
                      ▼
                Editor Review
```

This workflow ensures that articles cannot be modified once submitted unless an
editor explicitly requests revisions.

---

# Role Permissions

| Feature | Reader | Journalist | Editor | Administrator |
|---------|:------:|:----------:|:------:|:-------------:|
| View Articles | ✅ | ✅ | ✅ | ✅ |
| View Newsletters | ✅ | ✅ | ✅ | ✅ |
| Create Articles | ❌ | ✅ | ❌ | ✅ |
| Edit Articles | ❌ | Own revision requests | Pending articles | ✅ |
| Delete Articles | ❌ | Own pending articles | Pending articles | All |
| Review Articles | ❌ | ❌ | ✅ | ✅ |
| Approve Articles | ❌ | ❌ | ✅ | ✅ |
| Request Revisions | ❌ | ❌ | ✅ | ✅ |
| Create Publishers | ❌ | ❌ | ✅ | ✅ |
| Create Newsletters | ❌ | ❌ | ✅ | ✅ |

---

# Technology Stack

- Python
- Django
- Django REST Framework
- MariaDB
- HTML
- CSS
- Requests
- Pillow

---

# User Interface

The application uses Django templates and custom CSS to provide a responsive
web interface.

Current pages include:

- Home Dashboard
- Articles
- My Articles Dashboard
- Newsletters
- Publishers
- Journalists
- Review Articles
- Create Article
- Create Newsletter
- Create Publisher
- Django Administration Interface

Users are authenticated through the built-in Django authentication system and
assigned permissions automatically according to their selected role.

---

# Authentication

The application includes:

- User registration
- Login and logout
- Role selection
- Automatic Django Group assignment
- Django REST Framework Token Authentication

---

# Database Models

## CustomUser

Extends Django's built-in `AbstractUser` model to provide role-based
authentication and authorisation.

Features include:

- Reader, Journalist and Editor roles.
- Automatic Django Group assignment.
- Publisher subscriptions.
- Journalist subscriptions.
- Reverse relationships for articles and newsletters.

---

## Publisher

Represents a publication that manages journalists, editors, and published
content.

Each publisher can have multiple:

- Editors
- Journalists
- Articles
- Subscribers

---

## Article

Represents an individual news article.

Fields include:

- Title
- Content
- Author
- Publisher
- Creation timestamp
- Approval status
- Editorial feedback

Articles progress through an editorial approval workflow before publication.

---

## Newsletter

Represents a curated collection of approved articles.

Each newsletter contains:

- Title
- Description
- Author
- Creation date
- Many-to-many relationship with Articles

---

## ApprovedArticleLog

Stores approved articles that have been published through the editorial
approval process and submitted to the internal REST API.

---

# REST API

The project includes a RESTful API built using Django REST Framework.

## Available Endpoints

| Method | Endpoint | Description |
|---------|----------|-------------|
| GET | `/api/articles/` | List approved articles |
| GET | `/api/articles/subscribed/` | List subscribed articles |
| GET | `/api/articles/<id>/` | Retrieve article |
| POST | `/api/articles/create/` | Create article |
| POST | `/api/articles/<id>/approve/` | Approve article |
| PUT | `/api/articles/<id>/manage/` | Update article |
| DELETE | `/api/articles/<id>/manage/` | Delete article |
| POST | `/api/token/` | Obtain authentication token |

---

# API Authentication

The API uses Django REST Framework Token Authentication.

Obtain a token:

```text
POST /api/token/
```

Example request:

```json
{
    "username": "journalist_test",
    "password": "password"
}
```

Include the returned token in subsequent requests:

```text
Authorization: Token <token>
```

Role permissions are enforced across all protected endpoints.

---

# Design Decisions

Several architectural decisions were made during development to improve
maintainability and readability.

## Automatic Group Assignment

User group assignment is handled using Django signals.

This ensures that users are automatically added to the appropriate Django
Group regardless of whether they are created through:

- Registration
- Django Administration
- Automated tests
- Fixtures
- Django shell

---

## Editorial Approval Workflow

Article approval is implemented within the approval view rather than through
Django signals.

This approach was chosen because it:

- Keeps the workflow explicit.
- Simplifies debugging.
- Improves readability.
- Simplifies automated testing.

The approval workflow:

1. Marks the article as approved.
2. Emails subscribed readers.
3. Sends the approved article to the internal REST API.
4. Records the approval.
5. Displays confirmation to the editor.

---

## Editorial Revision Workflow

Rather than allowing journalists to continually edit submitted articles,
the application implements an editorial revision cycle.

Editors may:

- Approve an article.
- Request revisions.

Once revisions are requested:

- Editorial feedback is displayed.
- Editing becomes available.
- The journalist updates the article.
- The article is resubmitted for review.
- Editing is locked again until another revision request.

This closely reflects real editorial publishing systems.

---

## Permission-Based Deletion

Article deletion is controlled through model-level permission logic.

Deletion permissions are:

- Journalists may delete their own pending articles.
- Editors may delete pending articles.
- Administrators may delete any article.

Approved articles cannot be deleted by journalists or editors.

---

## Internal API Integration

Approving an article triggers an internal HTTP POST request using the
`requests` package.

The request is sent to the project's own REST endpoint:

```text
/api/approved/
```

This simulates an external system integration while remaining entirely within
the project.

---

# Installation

```bash
git clone <repository-url>

cd news_project

python -m venv venv

venv\Scripts\activate

pip install -r requirements.txt

python manage.py migrate

python manage.py setup_roles

python manage.py createsuperuser

python manage.py runserver
```

---

# MariaDB Configuration

The application was developed using MariaDB.

Configure the database connection within:

```text
settings.py
```

Run migrations:

```bash
python manage.py migrate
```

---

# Automated Testing

The project includes automated tests using Django REST Framework's
`APITestCase`.

Current coverage includes:

- Journalist can create articles.
- Reader cannot create articles.
- Reader only retrieves subscribed content.
- Editor can approve articles.
- Editor can delete articles.
- Approved articles endpoint returns approved content.
- Newsletter relationships behave correctly.
- Internal approval API integration is verified using mocking.

Run the test suite:

```bash
python manage.py test
```

---

# Screenshots

The following screenshots are included in the `screenshots/` directory.

```text
screenshots/

home_dashboard.png
articles.png
my_articles.png
newsletters.png
publishers.png
journalists.png
review_articles.png
create_newsletter.png
admin_panel.png
```

---

# Future Improvements

Potential future enhancements include:

- Production SMTP email integration.
- Rich text article editor.
- Image uploads.
- Newsletter scheduling.
- Search and filtering.
- Pagination.
- Docker deployment.
- Continuous Integration using GitHub Actions.
- Production deployment.

---

# Project Status

The project includes:

- Role-based authentication
- Editorial approval workflow
- Revision management
- Email notifications
- Internal REST API integration
- Token authentication
- MariaDB integration
- Automated testing
- Responsive user interface


----------------------------------------------


## Running with Docker Compose

This project includes a Docker Compose configuration that starts both the Django web application and a MariaDB database in separate containers.

### Prerequisites

* Docker Desktop installed and running
* Docker Compose (included with modern Docker Desktop)

### Build and start the application

From the project root, run:

```bash
docker compose up --build
```

Docker Compose will:

* Build the Django application image.
* Download and start a MariaDB container.
* Create a private Docker network so the application and database can communicate.
* Start the Django development server.

Once the containers are running, open your browser and navigate to:

```
http://localhost:8000
```

### Stopping the application

Press `Ctrl + C` in the terminal, then run:

```bash
docker compose down
```

The MariaDB data is stored in a persistent Docker volume, so your database will be retained between restarts.

### Database configuration

The application uses environment variables for database configuration. Default values are supplied through the Docker Compose configuration, making the project portable and easy to run on another machine without modifying the source code.

## Project Structure

* `news/` – Django application containing models, views, serializers, forms, templates and API endpoints.
* `news_project/` – Django project configuration.
* `docs/` – Sphinx source files and generated HTML documentation.
* `Dockerfile` – Builds the Django application image.
* `docker-compose.yml` – Starts the Django application together with a MariaDB database.
* `.dockerignore` – Excludes unnecessary files from the Docker build context.
* `requirements.txt` – Python package dependencies.
