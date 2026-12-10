# How the Campus Board works

## The files

| File | What it does and why it exists | Connects to |
|---|---|---|
| `app.py` | The web server. Decides what to send for each URL. | Uses `db_create.py`, `templates/`, `static/` |
| `db_create.py` | Creates the database if it does not exist yet. | Reads `schema.sql`; called by `app.py` |
| `schema.sql` | Describes the `users` and `messages` tables and adds sample rows. | Run by `db_create.py` |
| `templates/base.html` | The shared heading, menu and stylesheet link. | Every other template extends it |
| `templates/index.html` | The Home page: image and messages. | Gets `messages` from the `/` route |
| `templates/login.html`, `logout.html`, `create_message.html`, `create_user.html` | One page each, with just a heading for now. | One route each |
| `static/style.css` | How the pages look. | Linked in `base.html` |
| `static/board.svg` | The picture on Home. An SVG is an image written as text. | Shown by `index.html` |
| `test_setup.py` | Checks that the server starts and creates its tables. | Calls `create_app` |
| `requirements.txt` | The packages to install. | Used by `pip` |
| `.gitignore` | Files Git should not save, such as the database. | Git |
| `README.md` | Link to the lab instructions. | Nothing |

## 1. How FastAPI starts

You run:

```
python -m uvicorn app:app --reload
```

`uvicorn` is the program that listens for browsers. `app:app` means "in the file `app.py`, use the variable named `app`". `--reload` restarts the server when you save a Python file.

The last line of `app.py` makes that variable:

```python
app = create_app()
```

## 2. What `create_app` does

`create_app` builds the server and returns it. In order, it:

1. Creates the server with `FastAPI(...)`.
2. Remembers where the database file is: `app.state.database_path`.
3. Makes the `static` folder available to browsers with `app.mount`.
4. Tells Jinja where the HTML files are: `templates = Jinja2Templates(...)`.
5. Defines the routes.
6. Returns `app`.

The function takes `database_path` so that the test can use a temporary database instead of your real `social.db`.

When the server starts, `lifespan` calls `initialize_database`. If the database file already exists, nothing happens, so your data is kept. If it does not, `schema.sql` is run to create it.

`social.db` is created in the folder you run the command from, so always run it from `twitter-clone`.

## 3. How the routes work

A route connects a URL to a function.

```python
@app.get("/login")
def login(request: Request):
    return templates.TemplateResponse(request, "login.html")
```

- `@app.get("/login")` means "when a browser asks for `/login`, run the function below".
- `request` holds information about the browser's request. Writing `: Request` tells FastAPI to pass it in.
- `TemplateResponse` turns the HTML file into the page that is sent back.

The routes are `/`, `/login`, `/logout`, `/create_message` and `/create_user`. There is also `/health`, which returns `{"status": "ready"}`.

The Log in, Log out and Create pages do not do anything yet. The lab only asks for their headings.

## 4. How the database connection works

```python
with connect(request) as db:
    messages = db.execute(sql).fetchall()
```

- `connect` opens the database file and gives it to you as `db`.
- `db.execute(sql)` runs the query. `fetchall()` collects all the result rows into a list.
- When the indented block ends, changes are saved and the connection is closed. If there is an error, changes are undone and the connection is still closed.
- `connection.row_factory = sqlite3.Row` lets you read a column by name, such as `row["username"]`.

## 5. How the SQL JOIN gets messages and authors

A message stores only the author's number, `sender_id`. The name and age are in the `users` table.

```sql
SELECT messages.id, messages.message, messages.created_at,
       users.username, users.age
FROM messages
JOIN users ON messages.sender_id = users.id
ORDER BY messages.created_at DESC, messages.id DESC
```

- `JOIN ... ON` matches each message with the user whose `id` equals its `sender_id`.
- `ORDER BY ... DESC` puts the newest message first. If two have the same time, the larger id goes first.

Example: message 3 has `sender_id` 2. User 2 is `wren`, age 21. The result row holds the message and wren's details together.

## 6. How the data gets into the template

```python
return templates.TemplateResponse(request, "index.html", {"messages": messages})
```

The dictionary `{"messages": messages}` gives the template a variable named `messages`. In `index.html`:

```
{% for message in messages %}
  <article data-message-id="{{ message['id'] }}">
    <p>{{ message["message"] }}</p>
    <p>Posted by {{ message["username"] }} (age {{ message["age"] }})</p>
    <time datetime="{{ message['created_at'] }}">{{ message["created_at"] }}</time>
  </article>
{% endfor %}
```

- `{% ... %}` is an instruction, such as a loop.
- `{{ ... }}` prints a value.
- The loop makes one `<article>` per message.
- Jinja treats a printed value as plain text, so a message containing HTML tags is shown, not run.

The whole path is: **database → SQL query → `messages` list → `index.html` → browser**.

## 7. How templates extend `base.html`

`base.html` has the parts every page shares, and one empty space:

```
{% block content %}{% endblock %}
```

Each other page says which layout to use and what goes in the space:

```
{% extends "base.html" %}

{% block content %}
  <h2>Log in</h2>
{% endblock %}
```

To change the menu, you only edit `base.html`.

(`base.html` also has a `title` block, which sets the browser tab's name.)

## 8. How the image and CSS are served

```python
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
```

This means any URL starting with `/static` is a file from the `static` folder.

- `<link rel="stylesheet" href="/static/style.css">` in `base.html` loads the CSS on every page.
- `<img src="/static/board.svg" ...>` in `index.html` shows the picture.

`HERE` is the folder that contains `app.py`, so the files are found wherever you start the server from.

## The harder parts

These go beyond basic Python. All except the routes' `request: Request` came with the starter, and they are needed or part of the supplied setup.

| Code | Plain meaning | Why it is there |
|---|---|---|
| `@app.get(...)` (decorator) | Registers the function below it for a URL. | The normal way to make a FastAPI route. |
| `request: Request` (type hint) | Says what kind of value `request` is. | FastAPI needs it to pass the request in. |
| Functions inside `create_app` | The routes are defined inside another function. | So they can use that function's `app` and `templates`. |
| `@contextmanager` and `yield` in `connect` | Lets `connect` work with `with`. Code before `yield` runs first; code after runs at the end. | Closes the database every time. |
| `try` / `finally` | The `finally` part runs even after an error. | Same reason. |
| `lifespan`, `async def`, `@asynccontextmanager` | Code FastAPI runs when the server starts. | Creates the database at startup. |
| `Path(__file__).resolve().parent` | The folder this file is in. | Finds files reliably. |
| `closing(...)` in `db_create.py` | Closes the connection afterwards. | Avoids leaving the file open. |
| `if __name__ == "__main__":` | Runs only when you run that file directly. | Lets you run `python db_create.py`. |
| `tmp_path`, `TestClient`, `{row[0] for row in ...}` in `test_setup.py` | A temporary folder, a pretend browser, and a short loop that builds a set of table names. | Part of the supplied test. |
