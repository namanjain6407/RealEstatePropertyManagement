EstateOne — Real Estate Property Listing Management System
Live Application: https://realestatepropertymanagement.onrender.com
GitHub Repository: https://github.com/namanjain6407/RealEstatePropertyManagement

EstateOne is a web-based real estate property listing and management project. The application is deployed on Render and can be accessed using the live link above.
Branch note: This README is intended for the legacy main branch. The repository's integration branch contains a newer Flask + MongoDB Atlas implementation. Check the selected branch before following setup instructions.

Live Demo
Open the deployed application:

https://realestatepropertymanagement.onrender.com

The live deployment is hosted on Render. Availability may depend on the hosting service and its current deployment state.
Project Overview
EstateOne is designed to provide a web-based platform for real estate property listing and management. The project is built with a Python Flask backend and a browser-based frontend.

The original college assignment focuses on these entities:
- Property
- Agent
- Inquiry
- Location
And these core operations:
- Add a property listing.
- Search active properties by budget, room count and city.
- Update a listing price or its status.
- View property details and agent contact information.
- Remove sold properties from the active marketplace.
The exact features available in this branch should be confirmed from its source code.
Technology Stack
The legacy main branch was identified as the earlier Flask + MySQL implementation.
- Backend: Python, Flask
- Frontend: HTML, CSS and JavaScript
- Templates: Jinja2
- Database: MySQL
- Deployment: Render
See requirements.txt and the source code in this branch for the exact dependencies and configuration.
Getting Started Locally
Prerequisites
- Python
- pip
- MySQL configured for the application
1. Clone the repository
git clone https://github.com/namanjain6407/RealEstatePropertyManagement.git
cd RealEstatePropertyManagement
2. Select the intended branch
For the legacy application documented here:
git checkout main
3. Create and activate a virtual environment
Windows PowerShell:
python -m venv .venv
.venv\Scripts\Activate.ps1
Windows Command Prompt:
python -m venv .venv
.venv\Scripts\activate.bat
macOS/Linux:
python3 -m venv .venv
source .venv/bin/activate
4. Install dependencies
pip install -r requirements.txt
5. Configure the database
Configure MySQL according to the application's current source code and deployment configuration.

Do not place real database passwords or secret keys in source files or this README. Use environment variables for sensitive configuration. Never publish a real .env file.
6. Run locally
The legacy Flask entry point is app.py:
python app.py
Use the local URL printed by Flask in the terminal.
Deployment
The application is currently deployed on Render:

https://realestatepropertymanagement.onrender.com

Deployment configuration and environment variables should be managed through the hosting provider's settings. Do not commit production credentials to GitHub.
Security Notes
- Do not commit .env files, database passwords, or secret keys.
- Keep Flask secret keys outside source code and load them from environment configuration.
- Do not enable Flask debug mode in a public production deployment.
- If any credential was previously committed to Git history, rotate it; deleting it in a later commit does not remove it from earlier commits.
- Review repository history and all branches before making the repository public.
Repository Branches
The repository contains different development stages:
- main: Legacy Flask + MySQL application.
- integration: Newer Flask + MongoDB Atlas application, with MongoDB GridFS used for property image storage.
The two branches may have different files, database configuration and setup instructions. Make sure you are viewing the README for the branch you intend to use.
Future Improvements
Potential improvements should be selected after reviewing the current branch and assignment requirements. Possible areas include automated tests, stronger configuration management, input validation, and clearer deployment documentation.
