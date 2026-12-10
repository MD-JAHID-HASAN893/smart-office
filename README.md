# Smart Office Management System
**Live demo:** https://jahidhasan.pythonanywhere.com

**Demo logins** (password `Demo@12345`): HR `hr01` · Employee `emp01` · Admin access on request

A Django web app for office attendance, leave, tasks and meeting rooms,
with three roles (Admin, HR, Employee) and Google Gemini AI features.

## Features
- Check-in / check-out with automatic Late status (after 9:30 AM, Asia/Dhaka)
- Leave apply and approve with leave balance
- Task assign and status tracking
- Meeting room booking with overlap check
- AI: task description draft, formal leave letter, daily office insight

## Tech stack
Python, Django, SQLite, Tailwind CSS, Google Gemini (google-genai), Pydantic

## Setup
```bash
git clone https://github.com/MD-JAHID-HASAN893/smart-office.git
cd smart-office
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo_data
python manage.py runserver
```
Open http://127.0.0.1:8000/

## Project structure
- `config/` settings and main URLs
- `accounts/` custom user, roles, login
- `office/` attendance, leaves, tasks, rooms, dashboards
- `office/ai/` Gemini AI pipeline
- `office/management/commands/` demo data command
- `templates/` HTML templates

## Author
Md Jahid Hasan ([GitHub](https://github.com/MD-JAHID-HASAN893))