"""Tests for the message board. Run with: python -m pytest"""
import sqlite3
import pytest
from fastapi.testclient import TestClient
import app as app_module


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Every test gets its own empty database file, so tests cannot affect each other
    # and the real social.db is never touched.
    monkeypatch.setattr(app_module, "DATABASE", str(tmp_path / "test.db"))
    with TestClient(app_module.app) as test_client:
        yield test_client


def sign_up(client, username="sam", password="secret"):
    return client.post("/create_user", data={"username": username, "password": password},
                       follow_redirects=False)


def log_in(client, username="sam", password="secret"):
    return client.post("/login", data={"username": username, "password": password},
                       follow_redirects=False)


def make_user_and_log_in(client):
    sign_up(client)
    log_in(client)


def post_message(client, text):
    return client.post("/create_message", data={"message": text}, follow_redirects=False)


def run_sql(sql, values=()):
    db = sqlite3.connect(app_module.DATABASE)
    result = db.execute(sql, values).fetchall()
    db.commit()
    db.close()
    return result


def add_many_messages(how_many):
    run_sql("INSERT INTO users (username, password) VALUES ('filler', 'x')")
    for number in range(how_many):
        run_sql("INSERT INTO messages (sender_id, message, created_at) VALUES (1, ?, ?)",
                ("filler post " + str(number), "2026-01-01 00:00:%02d" % (number % 60)))


# ---------- Pages ----------

def test_all_pages_load(client):
    for url in ["/", "/login", "/create_user", "/health"]:
        assert client.get(url).status_code == 200


def test_creating_tables_again_keeps_existing_data(client):
    sign_up(client)
    app_module.create_tables()
    assert len(run_sql("SELECT * FROM users")) == 1


# ---------- Signup ----------

def test_signup_works_and_password_is_hashed(client):
    response = sign_up(client, "sam", "secret")
    assert response.status_code == 303
    rows = run_sql("SELECT username, password FROM users")
    assert rows[0][0] == "sam"
    assert rows[0][1] != "secret"
    assert "secret" not in rows[0][1]


def test_signup_rejects_empty_fields(client):
    assert sign_up(client, "", "secret").status_code == 400
    assert sign_up(client, "sam", "").status_code == 400
    assert sign_up(client, "   ", "secret").status_code == 400
    assert run_sql("SELECT * FROM users") == []


def test_signup_rejects_long_username(client):
    assert sign_up(client, "a" * 31, "secret").status_code == 400


def test_signup_rejects_duplicate_username(client):
    sign_up(client, "sam", "secret")
    response = sign_up(client, "sam", "other")
    assert response.status_code == 400
    assert "already taken" in response.text
    assert len(run_sql("SELECT * FROM users")) == 1


def test_same_username_works_in_a_new_test(client):
    # If databases were shared between tests, this would fail as a duplicate.
    assert sign_up(client, "sam", "secret").status_code == 303


# ---------- Login and logout ----------

def test_login_works(client):
    sign_up(client)
    response = log_in(client)
    assert response.status_code == 303
    assert "Logged in as sam" in client.get("/").text


def test_login_rejects_wrong_password(client):
    sign_up(client)
    response = log_in(client, "sam", "wrong")
    assert response.status_code == 400
    assert "Wrong username or password" in response.text
    assert "Logged in as" not in client.get("/").text


def test_login_rejects_unknown_user(client):
    assert log_in(client, "nobody", "secret").status_code == 400


def test_logout(client):
    make_user_and_log_in(client)
    client.get("/logout")
    assert "Logged in as" not in client.get("/").text
    assert post_message(client, "hello").status_code == 303
    assert run_sql("SELECT * FROM messages") == []


# ---------- Creating messages ----------

def test_post_requires_login(client):
    response = post_message(client, "hello")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert run_sql("SELECT * FROM messages") == []


def test_create_message_page_requires_login(client):
    response = client.get("/create_message", follow_redirects=False)
    assert response.headers["location"] == "/login"


def test_post_works_and_shows_on_home(client):
    make_user_and_log_in(client)
    response = post_message(client, "hello world")
    assert response.status_code == 303
    page = client.get("/").text
    assert "hello world" in page
    assert "Posted by sam" in page


def test_post_rejects_empty_message(client):
    make_user_and_log_in(client)
    assert post_message(client, "   ").status_code == 400
    assert run_sql("SELECT * FROM messages") == []


def test_post_rejects_long_message(client):
    make_user_and_log_in(client)
    assert post_message(client, "a" * 501).status_code == 400
    assert post_message(client, "a" * 500).status_code == 303


# ---------- SQL injection ----------

def test_sql_injection_in_login(client):
    sign_up(client, "sam", "secret")
    assert log_in(client, "' OR '1'='1", "' OR '1'='1").status_code == 400
    assert log_in(client, "sam' --", "anything").status_code == 400


def test_sql_injection_in_signup_username(client):
    evil = "x'); DROP TABLE messages; --"
    assert sign_up(client, evil, "secret").status_code == 303
    assert run_sql("SELECT username FROM users")[0][0] == evil
    run_sql("SELECT * FROM messages")  # the table still exists


def test_sql_injection_in_message(client):
    make_user_and_log_in(client)
    evil = "'); DROP TABLE users; --"
    assert post_message(client, evil).status_code == 303
    assert run_sql("SELECT message FROM messages")[0][0] == evil
    assert len(run_sql("SELECT * FROM users")) == 1


def test_sql_injection_in_search(client):
    make_user_and_log_in(client)
    post_message(client, "hello world")
    page = client.get("/", params={"q": "' OR 1=1 --"}).text
    assert "No messages found." in page
    assert "hello world" not in page


# ---------- Search ----------

def test_search(client):
    make_user_and_log_in(client)
    post_message(client, "I like apples")
    post_message(client, "I like bananas")
    page = client.get("/", params={"q": "apples"}).text
    assert "apples" in page
    assert "bananas" not in page


def test_search_with_no_results(client):
    make_user_and_log_in(client)
    post_message(client, "I like apples")
    assert "No messages found." in client.get("/", params={"q": "zebra"}).text


# ---------- Pagination ----------

def test_pagination_shows_50_per_page(client):
    add_many_messages(120)
    page1 = client.get("/").text
    page2 = client.get("/", params={"page": 2}).text
    page3 = client.get("/", params={"page": 3}).text
    assert page1.count("<article") == 50
    assert page2.count("<article") == 50
    assert page3.count("<article") == 20
    assert "Page 1 of 3" in page1
    assert "Next" in page1 and "Previous" not in page1
    assert "Previous" in page3 and "Next" not in page3


def test_pagination_pages_do_not_overlap(client):
    add_many_messages(60)
    page1 = client.get("/").text
    page2 = client.get("/", params={"page": 2}).text
    assert 'data-message-id="60"' in page1
    assert 'data-message-id="60"' not in page2
    assert 'data-message-id="10"' in page2


def test_pagination_page_out_of_range(client):
    add_many_messages(60)
    assert "Page 2 of 2" in client.get("/", params={"page": 99}).text
    assert "Page 1 of 2" in client.get("/", params={"page": 0}).text
    assert client.get("/", params={"page": "abc"}).status_code == 422


def test_pagination_works_with_search(client):
    add_many_messages(120)
    page = client.get("/", params={"q": "filler", "page": 3}).text
    assert page.count("<article") == 20
    assert "q=filler" in client.get("/", params={"q": "filler"}).text


# ---------- Markdown ----------

def test_markdown_formatting(client):
    make_user_and_log_in(client)
    post_message(client, "This is **bold** and *italic*")
    page = client.get("/").text
    assert "<strong>bold</strong>" in page
    assert "<em>italic</em>" in page


def test_markdown_does_not_allow_raw_html(client):
    make_user_and_log_in(client)
    post_message(client, "<script>alert('hi')</script>")
    page = client.get("/").text
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page


def test_markdown_blocks_javascript_links(client):
    make_user_and_log_in(client)
    post_message(client, "[click me](javascript:alert(1))")
    assert 'href="javascript' not in client.get("/").text


def test_username_is_escaped(client):
    sign_up(client, "<b>bob</b>", "secret")
    log_in(client, "<b>bob</b>", "secret")
    post_message(client, "hi")
    page = client.get("/").text
    assert "<b>bob</b>" not in page
    assert "&lt;b&gt;bob&lt;/b&gt;" in page
