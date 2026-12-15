# Campus Board

A message board for the CMC community, built with FastAPI and SQLite.

**Live site:** https://ashs-cmc-themed-twitter-clone.onrender.com

## Features

Accounts and posting: home feed (newest first), sign up with password confirmation, log in, log out, and posting for signed-in members.

Features to grade:

| Feature | Points | What it does |
|---|---|---|
| Search | 5 | Search the text of messages from the home page |
| Pagination | 5 | 50 messages per page with Next and Previous links |
| Markdown | 5 | Headings, emphasis, links and code in messages. Raw HTML is shown as text. |
| Edit and delete posts | Extra | Members can edit or delete their own posts. Edited posts show an "Edited" label. |
| Replies | Extra | Members can reply to a post. Replies appear under it and are deleted with it. |

## Setup

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

On Mac or Linux, activate with `source .venv/bin/activate`.

## Run

Initialize the database (creates `social.db` if it is missing and keeps it if it exists):

```
python db_create.py
```

Add the sample accounts, messages and replies (at least 101 messages, so there are three pages):

```
python seed.py
```

Start the server and open http://127.0.0.1:8000:

```
python -m uvicorn app:app --reload
```

The sample accounts are `quail`, `wren` and `finch`. `seed.py` is safe to run again: it only adds messages while the database has fewer than 101.

## Test

```
python -m pytest
```

Every test builds its own app with `create_app(tmp_path / "test.db")`, so the tests never touch `social.db`.

## Deploy to Render

Render runs on the Free plan, with these settings:

- Build command: `python -m pip install -r requirements.txt`
- Start command: `python seed.py && python -m uvicorn app:app --host 0.0.0.0 --port $PORT`
- Environment variable: `SECRET_KEY` (a long random value; the app will not start on Render without it)

Render's free service erases `social.db` when it sleeps, restarts or redeploys. The start command runs `seed.py` first, so the sample accounts and 101 messages come back automatically after every reset. Accounts and posts created on the site are lost.
