# EstateOne – Real Estate Property Listing Management System

EstateOne is a full-stack web application for managing real estate property listings, buyer inquiries, agent approvals, and property imagery. Built with Python, Flask, and MongoDB Atlas, it uses MongoDB GridFS for storing and streaming property images and provides dedicated interfaces for Buyers, Agents, and Administrators.

---

## Project Overview

EstateOne streamlines property discovery and listing management through a role-based architecture:

- **Public & Buyer Experience:** Visitors can browse and search available properties and view detailed property pages with image galleries. Authenticated **Buyers** can submit inquiries directly on listings.
- **Agent Experience:** Real estate **Agents** can register, await Admin approval, publish new property listings, upload and delete property photos stored in MongoDB GridFS, update listing prices, mark properties as **Sold**, and track buyer inquiries for their listings.
- **Admin Experience:** **Administrators** review and approve/reject pending Agent accounts, monitor inquiries across the platform, and manage listing prices, Sold status, and property images.

---

## Main Features

- **Role-Based Authentication & Session Access Control:** Secure password hashing (`werkzeug.security`) and Flask session management for `Buyer`, `Agent`, and `Admin` roles.
- **Agent Approval Workflow:** Newly registered Agents start in `Pending` status and must be approved by an Admin before creating or managing listings.
- **Property Listing Management:** Searchable property catalog, detailed property view, price updates, and `Sold` status transitions.
- **MongoDB GridFS Image Storage:** Upload up to **5 images per property** (max **2 MB** each; **JPEG**, **PNG**, **WebP** validated by magic bytes), streamed via `/api/images/<file_id>` and deleted cleanly from both GridFS and property metadata.
- **Buyer Inquiry Management:** Authenticated Buyers submit inquiries on active listings; Agents and Admins update inquiry status (`New`, `Contacted`, `Closed`).
- **Admin Dashboard:** Dedicated portal to review pending Agents and oversee platform-wide inquiries.
- **CLI Admin Utilities:** Interactive terminal scripts (`seed_admin.py` and `reset_admin_password.py`) using hidden `getpass` password prompts.

---

## User Roles

| Role | Registration | Capabilities |
| :--- | :--- | :--- |
| **Buyer** | Public (`/register`, `/api/register`) | Browse/search listings, view property details and images, submit property inquiries (`/api/inquiries`). |
| **Agent** | Public (`/register`, `/api/register`) — requires Admin approval | Create listings (`/add-property`, `POST /api/agent/properties`), view own listings, upload/delete images on own non-Sold listings, update prices, mark own listings as `Sold`, view and update status of inquiries on own listings (`/agent/inquiries`). |
| **Admin** | CLI only (`python seed_admin.py`) | Approve or reject pending Agents (`/admin/dashboard`), view all inquiries (`/api/admin/inquiries`), update inquiry status, update property prices, mark properties as `Sold`, and upload/delete property images. |

---

## Property Management Features

- **Search & Discovery:** Public listing search (`GET /api/properties`) and property detail retrieval (`GET /api/properties/<property_id>`).
- **Create Listings:** Approved Agents can add new property listings via `/add-property` (`POST /api/agent/properties`), stored in the `properties` collection with location references in `locations`.
- **Update Price & Mark as Sold:** Approved Agents (for their own listings) and Admins can update listing prices (`PATCH /api/properties/<property_id>`) via `/update-property` and mark properties as `Sold` (`PATCH /api/properties/<property_id>/sold`). Once `Sold`, images cannot be added or deleted.
- **GridFS Property Images (`property_images.py`):**
  - Uses `gridfs.GridFSBucket(db, bucket_name="property_images")` initialized in `database.py`.
  - Enforces a maximum of **5 images per property** and **2 MB** (`2,097,152` bytes) per image.
  - Validates actual file magic bytes for **JPEG**, **PNG**, and **WebP**.
  - Stores binary data in GridFS (`property_images.files` / `property_images.chunks`) and stores image metadata references (`file_id`, `public_id`, `filename`, `content_type`, `size_bytes`, `uploaded_at`, `url`) in the property document's `images` array.
  - Streams images publicly at `GET /api/images/<file_id>` with `X-Content-Type-Options: nosniff` and deletes them via `DELETE /api/properties/<property_id>/images/<file_id>`.

---

## Buyer Inquiry Management

- **Submitting Inquiries:** Authenticated `Buyer` accounts can submit inquiries on property listings via `POST /api/inquiries`.
- **Viewing Inquiries:**
  - Agents view inquiries for their own listings at `/agent/inquiries` (`GET /api/agent/inquiries`).
  - Admins view all platform inquiries in the Admin Dashboard (`GET /api/admin/inquiries`).
- **Status Updates:** Agents (for their own listings) and Admins can update inquiry status between `New`, `Contacted`, and `Closed` via `PATCH /api/inquiries/<inquiry_id>/status`.

---

## Agent Approval Workflow

1. An Agent registers through `/register` (`POST /api/register`) with `role="Agent"`.
2. Their user account is created with `status="Pending"` in `users` and an agent profile in `agents`.
3. An Admin signs in and opens `/admin/dashboard`.
4. The Admin reviews pending Agents (`GET /api/admin/pending-agents`) and either approves (`POST /api/admin/agents/<agent_id>/approve`) or rejects (`POST /api/admin/agents/<agent_id>/reject`) the application.
5. Only `Approved` Agents with `Active` user accounts can create or manage property listings.

---

## Admin Dashboard

Accessible at `/admin/dashboard` for authenticated `Admin` users:
- Lists pending Agent registrations with approve/reject actions.
- Displays platform-wide buyer inquiries with status management (`New`, `Contacted`, `Closed`).

---

## Technology Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript (ES Modules)
- **Backend:** Python, Flask, Gunicorn
- **Database:** MongoDB Atlas (`pymongo`, `dnspython`)
- **Image Storage:** MongoDB GridFS (`gridfs.GridFSBucket`)
- **Environment Management:** `python-dotenv`

---

## Actual Project Folder Structure

```text
RealEstateProject/
├── .env.example              # Environment variable template (MONGODB_URI, SECRET_KEY)
├── .gitignore                # Git ignore rules (.env, .venv, __pycache__, etc.)
├── README.md                 # Project documentation
├── requirements.txt          # Python dependencies
├── app_mongo.py              # Active Flask + MongoDB application entry point
├── database.py               # MongoDB Atlas connection & GridFSBucket initialization
├── auth.py                   # User registration and login logic
├── admin.py                  # Agent approval and rejection logic
├── properties.py             # Property CRUD, search, price update, and Sold logic
├── property_images.py        # GridFS image upload, streaming, and deletion
├── inquiries.py              # Buyer inquiry creation and status updates
├── seed_admin.py             # CLI script to create an initial Admin account
├── reset_admin_password.py   # CLI script to reset an existing Admin password
├── static/                   # CSS stylesheets and modular frontend JavaScript
│   ├── login.css
│   ├── style.css
│   ├── update_property.css
│   └── js/
│       ├── admin.js
│       ├── api.js
│       ├── auth.js
│       ├── images.js
│       ├── inquiries.js
│       └── properties.js
└── templates/                # Jinja2 HTML templates
    ├── add_property.html
    ├── admin_dashboard.html
    ├── agent_inquiries.html
    ├── index.html
    ├── login.html
    ├── property_details.html
    ├── register.html
    └── update_property.html
```

---

## Prerequisites

- **Python 3.10+** (required for type union syntax such as `str | None` in `property_images.py`)
- **pip** (Python package manager)
- **Git** (for cloning the repository)
- A **MongoDB Atlas** account and cluster

---

## Installation Instructions

1. **Clone the repository:**

   ```bash
   git clone https://github.com/namanjain6407/RealEstatePropertyManagement.git
   cd RealEstatePropertyManagement
   ```

2. **Virtual Environment Setup:**

   **Windows (PowerShell):**
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

   **Windows (Command Prompt):**
   ```cmd
   python -m venv .venv
   .venv\Scripts\activate.bat
   ```

   **macOS / Linux:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Dependencies Installation:**

   ```bash
   pip install -r requirements.txt
   ```

   `requirements.txt` installs: `Flask`, `pymongo`, `dnspython`, `python-dotenv`, and `gunicorn`.

---

## MongoDB Atlas Configuration

1. Sign in to [MongoDB Atlas](https://www.mongodb.com/atlas) and create a cluster.
2. In **Database Access**, create a database user with read/write privileges for the `real_estate_db` database.
3. In **Network Access**, add your IP address (or configure appropriate network rules for your hosting environment).
4. In **Database -> Connect -> Drivers**, copy your Python `mongodb+srv://` connection string and replace the username/password placeholders with your database user's credentials.
5. At runtime, `database.py` connects to the `real_estate_db` database (using collections `users`, `agents`, `properties`, `locations`, `inquiries`) and initializes the `property_images` GridFS bucket (`property_images.files` and `property_images.chunks`).

---

## Environment Variables Configuration

1. Copy `.env.example` to `.env` in the project root:

   **Windows (PowerShell):**
   ```powershell
   Copy-Item .env.example .env
   ```

   **macOS / Linux:**
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` and provide your own values:

   ```env
   MONGODB_URI=your_mongodb_atlas_connection_string
   SECRET_KEY=your_strong_random_secret_key
   ```

   - **`MONGODB_URI`** *(required)*: MongoDB Atlas connection string read by `database.py`.
   - **`SECRET_KEY`** *(required)*: Secret key used by Flask (`app_mongo.py`) to sign session cookies. Generate one locally with:
     ```bash
     python -c "import secrets; print(secrets.token_hex(32))"
     ```
   - **`PORT`** *(optional)*: Port for `app_mongo.py` (defaults to `5000`).
   - **`FLASK_DEBUG`** *(optional)*: Set to `true` or `1` to enable Flask debug mode locally (defaults to `False`).

---

## Admin Account Setup

Admin accounts cannot be created through the public `/register` page. Create the initial Admin user using the interactive CLI script:

```bash
python seed_admin.py
```

You will be prompted for the Admin name, email address, and password (minimum 8 characters, entered securely via `getpass.getpass()`).

To reset an existing Admin account's password (minimum 12 characters, also using `getpass.getpass()`), run:

```bash
python reset_admin_password.py
```

---

## How to Run the Application

1. Activate your virtual environment and ensure `.env` is configured.
2. Run the active Flask + MongoDB entry point:

   ```bash
   python app_mongo.py
   ```

3. Open `http://127.0.0.1:5000` in your browser.
4. For production WSGI serving (Linux/macOS):

   ```bash
   gunicorn app_mongo:app
   ```

---

## Application URLs and Important Routes

### Web Pages
| Route | Method | Access | Description |
| :--- | :--- | :--- | :--- |
| `/` | `GET` | Public | Home page with property search and listings |
| `/property/<property_id>` | `GET` | Public | Property details and GridFS photo gallery |
| `/register` | `GET` | Public | Buyer / Agent registration page |
| `/login` | `GET`, `POST` | Public | User login page |
| `/logout` | `GET` | Authenticated | Clears session and redirects to login |
| `/add-property` | `GET` | Approved Agent | Create property listing and upload images |
| `/update-property` | `GET` | Approved Agent / Admin | Update property price or mark as Sold |
| `/agent/inquiries` | `GET` | Approved Agent | View and manage buyer inquiries |
| `/admin/dashboard` | `GET` | Admin | Approve/reject Agents and manage inquiries |
| `/db-check` | `GET` | Public | Pings MongoDB Atlas to verify connectivity |

### Key JSON & Media API Endpoints
- **Auth:** `POST /api/register`, `POST /api/login`, `POST /api/logout`, `GET /api/auth/me`
- **Admin:** `GET /api/admin/pending-agents`, `POST /api/admin/agents/<agent_id>/approve`, `POST /api/admin/agents/<agent_id>/reject`, `GET /api/admin/inquiries`
- **Properties:** `GET /api/properties`, `GET /api/properties/<property_id>`, `POST /api/agent/properties`, `GET /api/agent/properties`, `PATCH /api/properties/<property_id>`, `PATCH /api/properties/<property_id>/sold`
- **GridFS Images:** `POST /api/properties/<property_id>/images`, `GET /api/images/<file_id>`, `DELETE /api/properties/<property_id>/images/<file_id>`
- **Inquiries:** `POST /api/inquiries`, `GET /api/agent/inquiries`, `PATCH /api/inquiries/<inquiry_id>/status`

---

## Security Notes

- **Never commit `.env`:** `.env` is excluded by `.gitignore` and holds your live `MONGODB_URI` and `SECRET_KEY`.
- **Use a strong `SECRET_KEY`:** Always generate a cryptographically random `SECRET_KEY` before deploying.
- **Keep `FLASK_DEBUG=False` in production:** Do not enable debug mode on public servers.
- **Restrict MongoDB Atlas Network Access:** Limit database network access to trusted IPs or your hosting provider's network rules.

---

## Future Improvements

- Add automated unit and integration tests (`pytest`) covering authentication, property CRUD, GridFS image handling, and inquiry workflows.
- Add pagination controls and saved-search or favorites functionality for Buyers.
- Add email notifications for Agent approval decisions and new Buyer inquiries.
- Add a `Procfile` and containerization (`Dockerfile`) for streamlined cloud deployment.
