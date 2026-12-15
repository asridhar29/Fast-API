# Campus Board

A small social media site built with FastAPI and SQLite. People can sign up, log in,
post messages and log out. The home page shows every message, newest first.

**Live site (Render):** not deployed yet. Put the URL here after deploying.

## Features

Required: home feed, sign up, log in, create a message, log out.

Extra features:

1. **Search.** The box on the home page shows only messages that contain the words you type (`/?q=tea`).
2. **Pagination.** The home page shows 50 messages per page, with Previous and Next links (`/?page=2`). Search and pages work together.
3. **Markdown.** Messages can use Markdown such as `**bold**`, `*italic*` and `[a link](https://example.com)`. Raw HTML is not allowed: `<script>` is shown as plain text.

## Run it on your computer

Use Python 3.10 or newer. Run these commands in the project folder.

```
python -m venv .venv
.venv\Scripts\activate          (Mac/Linux: source .venv/bin/activate)
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

Then open http://127.0.0.1:8000. The database file `social.db` is created the first time the app starts, and its data is kept between restarts.

## Run the tests

```
python -m pytest
```

Each test uses its own temporary database, so your real `social.db` is never touched and the tests can be run again and again.

## Demo accounts and posts

```
python seed.py
```

This adds three users (password in brackets): `quail` (acorn), `wren` (thistle), `finch` (poppy), plus 63 posts, which is enough for a second page.
It does nothing if the demo users already exist. To start over, stop the server, delete `social.db`, and run `python seed.py` again.

## Deploy to Render

1. Push this repository to GitHub.
2. On render.com choose **New > Blueprint** and pick the repository (it reads `render.yaml`).
   Or choose **New > Web Service** and use: build command `pip install -r requirements.txt`,
   start command `uvicorn app:app --host 0.0.0.0 --port $PORT`, health check path `/health`,
   and an environment variable `SECRET_KEY` set to any long random text.
3. When the deploy finishes, open the Render URL, then sign up, log in, post and log out to check it.
4. Paste the URL at the top of this README.

**Important:** SQLite is a file. On Render's free plan the file system is erased on every deploy and restart, so accounts and posts disappear.
To keep data, use a paid plan with a disk: add a disk mounted at `/var/data` and set the environment variable `DATABASE_PATH` to `/var/data/social.db`.
The app creates the tables when it starts and never overwrites an existing database.
On a service with a shell you can run `python seed.py` to add the demo data.

## Files

- `app.py` - all the routes, password hashing and database code
- `schema.sql` - the `users` and `messages` tables
- `seed.py` - adds demo accounts and posts
- `test_app.py` - the tests
- `templates/` - the HTML pages
- `static/` - the CSS and the picture on the home page
- `render.yaml` - Render settings
