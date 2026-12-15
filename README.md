# Campus Board

A small message board built with FastAPI and SQLite.

## Features

- Home feed with the newest messages first
- User registration, login and logout
- Logged-in users can post messages
- Search messages
- Pagination, 50 messages per page
- Markdown formatting in messages (raw HTML is not allowed)

**Live site:** https://ashs-cmc-themed-twitter-clone.onrender.com

The free Render plan erases the database whenever the service restarts or redeploys.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

On Mac or Linux, activate with `source .venv/bin/activate`.

## Run

```
python -m uvicorn app:app --reload
```

Open http://127.0.0.1:8000. The database, `social.db`, is created on first start.

To add demo accounts and posts, run `python seed.py`.

## Test

```
python -m pytest
```
