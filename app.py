from contextlib import asynccontextmanager, contextmanager
import hashlib
import hmac
import os
import sqlite3
from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markdown_it import MarkdownIt
from starlette.middleware.sessions import SessionMiddleware
from db_create import DEFAULT_DATABASE, FOLDER, initialize_database

# The development key is only for running on your own computer.
# Render must supply its own SECRET_KEY.
SECRET_KEY = os.environ.get("SECRET_KEY")
if SECRET_KEY is None:
    if os.environ.get("RENDER") == "true":
        raise RuntimeError("Set the SECRET_KEY environment variable on Render.")
    SECRET_KEY = "development-only-key"

POSTS_PER_PAGE = 50

# "js-default" does not allow raw HTML, so <script> shows up as plain text.
markdown = MarkdownIt("js-default")

templates = Jinja2Templates(directory=os.path.join(FOLDER, "templates"))


@contextmanager
def connect(request):
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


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
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    with connect(request) as db:
        user = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        return None
    return user["username"]


def text_problem(text, name):
    if text == "":
        return "The " + name + " cannot be empty."
    if len(text) > 500:
        return "The " + name + " can be at most 500 characters."
    return ""


def find_message(request, message_id):
    with connect(request) as db:
        message = db.execute(
            "SELECT messages.id, messages.sender_id, messages.message, users.username "
            "FROM messages JOIN users ON messages.sender_id = users.id "
            "WHERE messages.id = ?", (message_id,)).fetchone()
    if message is None:
        raise HTTPException(status_code=404, detail="That message does not exist.")
    return message


def find_own_message(request, message_id):
    message = find_message(request, message_id)
    if message["sender_id"] != request.session["user_id"]:
        raise HTTPException(status_code=403, detail="You can only change your own messages.")
    return message


def show_page(request, page_name, data, status_code=200):
    data["username"] = get_username(request)
    return templates.TemplateResponse(request, page_name, data, status_code=status_code)


def create_app(database_path=DEFAULT_DATABASE):
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.database_path = os.path.abspath(database_path)
    app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)
    app.mount("/static", StaticFiles(directory=os.path.join(FOLDER, "static")), name="static")

    @app.get("/health")
    def health():
        return {"status": "ready"}

    @app.get("/")
    def home(request: Request, q="", page="1"):
        if page.isdecimal() and len(page) < 10:
            page = int(page)
        else:
            page = 1
        search = "%" + q + "%"

        with connect(request) as db:
            total = db.execute(
                "SELECT COUNT(*) FROM messages WHERE message LIKE ?", (search,)
            ).fetchone()[0]

            total_pages = total // POSTS_PER_PAGE
            if total % POSTS_PER_PAGE > 0:
                total_pages = total_pages + 1
            if total_pages == 0:
                total_pages = 1
            if page > total_pages:
                page = total_pages
            if page < 1:
                page = 1
            skip = (page - 1) * POSTS_PER_PAGE

            sql = """
                SELECT messages.id, messages.message, messages.created_at,
                       messages.edited_at, users.username
                FROM messages
                JOIN users ON messages.sender_id = users.id
                WHERE messages.message LIKE ?
                ORDER BY messages.created_at DESC, messages.id DESC
                LIMIT ? OFFSET ?
            """
            rows = db.execute(sql, (search, POSTS_PER_PAGE, skip)).fetchall()

            messages = []
            for row in rows:
                replies = db.execute(
                    "SELECT replies.reply, replies.created_at, users.username "
                    "FROM replies JOIN users ON replies.sender_id = users.id "
                    "WHERE replies.message_id = ? ORDER BY replies.created_at, replies.id",
                    (row["id"],)).fetchall()
                messages.append({
                    "id": row["id"],
                    "html": markdown.render(row["message"]),
                    "poster": row["username"],
                    "created_at": row["created_at"],
                    "edited_at": row["edited_at"],
                    "replies": replies,
                })

        data = {"messages": messages, "q": q, "page": page, "total_pages": total_pages}
        return show_page(request, "index.html", data)

    @app.get("/create_user")
    def create_user_page(request: Request):
        return show_page(request, "create_user.html", {"error": ""})

    @app.post("/create_user")
    def create_user(request: Request, username=Form(""), password=Form(""), confirm=Form("")):
        username = username.strip()
        if username == "" or password == "":
            return show_page(request, "create_user.html",
                             {"error": "Please fill in a username and a password."}, 400)
        if password != confirm:
            return show_page(request, "create_user.html",
                             {"error": "The two passwords do not match."}, 400)
        if len(username) > 30:
            return show_page(request, "create_user.html",
                             {"error": "The username can be at most 30 characters."}, 400)

        try:
            with connect(request) as db:
                db.execute("INSERT INTO users (username, password) VALUES (?, ?)",
                           (username, hash_password(password)))
        except sqlite3.IntegrityError:
            # The username column is UNIQUE, so a repeated name fails here.
            return show_page(request, "create_user.html",
                             {"error": "That username is already taken."}, 400)
        return RedirectResponse("/login", status_code=303)

    @app.get("/login")
    def login_page(request: Request):
        return show_page(request, "login.html", {"error": ""})

    @app.post("/login")
    def login(request: Request, username=Form(""), password=Form("")):
        with connect(request) as db:
            user = db.execute("SELECT id, password FROM users WHERE username = ?",
                              (username.strip(),)).fetchone()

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
    def create_message(request: Request, message=Form("")):
        if get_username(request) is None:
            return RedirectResponse("/login", status_code=303)

        message = message.strip()
        problem = text_problem(message, "message")
        if problem != "":
            return show_page(request, "create_message.html", {"error": problem}, 400)

        with connect(request) as db:
            db.execute("INSERT INTO messages (sender_id, message) VALUES (?, ?)",
                       (request.session["user_id"], message))
        return RedirectResponse("/", status_code=303)

    @app.get("/edit_message/{message_id}")
    def edit_message_page(request: Request, message_id: int):
        if get_username(request) is None:
            return RedirectResponse("/login", status_code=303)
        message = find_own_message(request, message_id)
        data = {"error": "", "message_id": message_id, "text": message["message"]}
        return show_page(request, "edit_message.html", data)

    @app.post("/edit_message/{message_id}")
    def edit_message(request: Request, message_id: int, message=Form("")):
        if get_username(request) is None:
            return RedirectResponse("/login", status_code=303)
        find_own_message(request, message_id)

        message = message.strip()
        problem = text_problem(message, "message")
        if problem != "":
            data = {"error": problem, "message_id": message_id, "text": message}
            return show_page(request, "edit_message.html", data, 400)

        with connect(request) as db:
            db.execute("UPDATE messages SET message = ?, edited_at = current_timestamp "
                       "WHERE id = ?", (message, message_id))
        return RedirectResponse("/", status_code=303)

    @app.post("/delete_message/{message_id}")
    def delete_message(request: Request, message_id: int):
        if get_username(request) is None:
            return RedirectResponse("/login", status_code=303)
        find_own_message(request, message_id)

        with connect(request) as db:
            db.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        return RedirectResponse("/", status_code=303)

    @app.get("/reply/{message_id}")
    def reply_page(request: Request, message_id: int):
        if get_username(request) is None:
            return RedirectResponse("/login", status_code=303)
        original = find_message(request, message_id)
        data = {"error": "", "message_id": message_id, "original": original,
                "original_html": markdown.render(original["message"])}
        return show_page(request, "reply.html", data)

    @app.post("/reply/{message_id}")
    def create_reply(request: Request, message_id: int, reply=Form("")):
        if get_username(request) is None:
            return RedirectResponse("/login", status_code=303)
        original = find_message(request, message_id)

        reply = reply.strip()
        problem = text_problem(reply, "reply")
        if problem != "":
            data = {"error": problem, "message_id": message_id, "original": original,
                    "original_html": markdown.render(original["message"])}
            return show_page(request, "reply.html", data, 400)

        with connect(request) as db:
            db.execute("INSERT INTO replies (message_id, sender_id, reply) VALUES (?, ?, ?)",
                       (message_id, request.session["user_id"], reply))
        return RedirectResponse("/", status_code=303)

    return app


app = create_app()
