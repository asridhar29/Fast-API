"""Campus Board: a small message board built with FastAPI and SQLite."""
from contextlib import asynccontextmanager
import hashlib
import hmac
import os
import sqlite3
from fastapi import FastAPI, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markdown_it import MarkdownIt
from starlette.middleware.sessions import SessionMiddleware

FOLDER = os.path.dirname(os.path.abspath(__file__))

# These can be changed with environment variables (Render does this).
DATABASE = os.environ.get("DATABASE_PATH", os.path.join(FOLDER, "social.db"))
SECRET_KEY = os.environ.get("SECRET_KEY", "local-development-key")

POSTS_PER_PAGE = 50

# "js-default" does not allow raw HTML, so <script> shows up as plain text.
markdown = MarkdownIt("js-default")


def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def create_tables():
    # schema.sql uses CREATE TABLE IF NOT EXISTS, so existing data is kept.
    with open(os.path.join(FOLDER, "schema.sql")) as schema_file:
        schema = schema_file.read()
    db = get_db()
    db.executescript(schema)
    db.close()


@asynccontextmanager
async def lifespan(app):
    create_tables()
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)
app.mount("/static", StaticFiles(directory=os.path.join(FOLDER, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(FOLDER, "templates"))


def hash_password(password, salt=None):
    """Return 'salt$hash'. A new random salt is made when none is given."""
    if salt is None:
        salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000)
    return salt + "$" + digest.hex()


def password_is_correct(password, saved_password):
    salt = saved_password.split("$")[0]
    return hmac.compare_digest(hash_password(password, salt), saved_password)


def get_username(request):
    """Return the logged-in username, or None if nobody is logged in."""
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    db = get_db()
    user = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    db.close()
    if user is None:
        return None
    return user["username"]


def show_page(request, page_name, data, status_code=200):
    data["username"] = get_username(request)
    return templates.TemplateResponse(request, page_name, data, status_code=status_code)


@app.get("/health")
def health():
    return {"status": "ready"}


@app.get("/")
def home(request: Request, q: str = "", page: int = 1):
    search = "%" + q + "%"

    db = get_db()
    total = db.execute(
        "SELECT COUNT(*) FROM messages WHERE message LIKE ?", (search,)
    ).fetchone()[0]

    total_pages = (total + POSTS_PER_PAGE - 1) // POSTS_PER_PAGE
    if total_pages == 0:
        total_pages = 1
    if page > total_pages:
        page = total_pages
    if page < 1:
        page = 1
    skip = (page - 1) * POSTS_PER_PAGE

    sql = """
        SELECT messages.id, messages.message, messages.created_at, users.username
        FROM messages
        JOIN users ON messages.sender_id = users.id
        WHERE messages.message LIKE ?
        ORDER BY messages.created_at DESC, messages.id DESC
        LIMIT ? OFFSET ?
    """
    rows = db.execute(sql, (search, POSTS_PER_PAGE, skip)).fetchall()
    db.close()

    messages = []
    for row in rows:
        messages.append({
            "id": row["id"],
            "html": markdown.render(row["message"]),
            "poster": row["username"],
            "created_at": row["created_at"],
        })

    data = {"messages": messages, "q": q, "page": page, "total_pages": total_pages}
    return show_page(request, "index.html", data)


@app.get("/create_user")
def create_user_page(request: Request):
    return show_page(request, "create_user.html", {"error": ""})


@app.post("/create_user")
def create_user(request: Request, username: str = Form(""), password: str = Form("")):
    username = username.strip()
    if username == "" or password == "":
        return show_page(request, "create_user.html",
                         {"error": "Please fill in a username and a password."}, 400)
    if len(username) > 30:
        return show_page(request, "create_user.html",
                         {"error": "The username can be at most 30 characters."}, 400)

    db = get_db()
    try:
        db.execute("INSERT INTO users (username, password) VALUES (?, ?)",
                   (username, hash_password(password)))
        db.commit()
    except sqlite3.IntegrityError:
        # The username column is UNIQUE, so a repeated name fails here.
        db.close()
        return show_page(request, "create_user.html",
                         {"error": "That username is already taken."}, 400)
    db.close()
    return RedirectResponse("/login", status_code=303)


@app.get("/login")
def login_page(request: Request):
    return show_page(request, "login.html", {"error": ""})


@app.post("/login")
def login(request: Request, username: str = Form(""), password: str = Form("")):
    db = get_db()
    user = db.execute("SELECT id, password FROM users WHERE username = ?",
                      (username.strip(),)).fetchone()
    db.close()

    if user is None or not password_is_correct(password, user["password"]):
        return show_page(request, "login.html",
                         {"error": "Wrong username or password."}, 400)

    request.session["user_id"] = user["id"]
    return RedirectResponse("/", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@app.get("/create_message")
def create_message_page(request: Request):
    if get_username(request) is None:
        return RedirectResponse("/login", status_code=303)
    return show_page(request, "create_message.html", {"error": ""})


@app.post("/create_message")
def create_message(request: Request, message: str = Form("")):
    if get_username(request) is None:
        return RedirectResponse("/login", status_code=303)

    message = message.strip()
    if message == "":
        return show_page(request, "create_message.html",
                         {"error": "The message cannot be empty."}, 400)
    if len(message) > 500:
        return show_page(request, "create_message.html",
                         {"error": "The message can be at most 500 characters."}, 400)

    db = get_db()
    db.execute("INSERT INTO messages (sender_id, message) VALUES (?, ?)",
               (request.session["user_id"], message))
    db.commit()
    db.close()
    return RedirectResponse("/", status_code=303)
