import html
import sqlite3
import pytest
from fastapi.testclient import TestClient
from app import create_app
from db_create import initialize_database
import seed


@pytest.fixture
def client(tmp_path):
    # Every test gets its own app and its own empty database file.
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as test_client:
        yield test_client


def run_sql(client, sql, values=()):
    db = sqlite3.connect(client.app.state.database_path)
    result = db.execute(sql, values).fetchall()
    db.commit()
    db.close()
    return result


def sign_up(client, username="sam", password="secret", confirm=None):
    if confirm is None:
        confirm = password
    return client.post("/create_user",
                       data={"username": username, "password": password, "confirm": confirm},
                       follow_redirects=False)


def log_in(client, username="sam", password="secret"):
    return client.post("/login", data={"username": username, "password": password},
                       follow_redirects=False)


def make_user_and_log_in(client):
    sign_up(client)
    log_in(client)


def post_message(client, text):
    return client.post("/create_message", data={"message": text}, follow_redirects=False)


def add_many_messages(client, how_many, prefix="filler post "):
    db = sqlite3.connect(client.app.state.database_path)
    db.execute("INSERT OR IGNORE INTO users (username, password) VALUES ('filler', 'x')")
    user_id = db.execute("SELECT id FROM users WHERE username = 'filler'").fetchone()[0]
    for number in range(how_many):
        db.execute("INSERT INTO messages (sender_id, message) VALUES (?, ?)",
                   (user_id, prefix + str(number)))
    db.commit()
    db.close()


def article_ids(page_html):
    parts = page_html.split('<article data-message-id="')[1:]
    return [part.split('"')[0] for part in parts]


# ---------- Application factory and pages ----------

def test_all_pages_load(client):
    for url in ["/", "/login", "/create_user", "/health"]:
        assert client.get(url).status_code == 200


def test_each_app_uses_its_own_database(tmp_path):
    first = create_app(tmp_path / "first.db")
    second = create_app(tmp_path / "second.db")
    with TestClient(first) as first_client, TestClient(second) as second_client:
        sign_up(first_client, "only_in_first")
        assert len(run_sql(first_client, "SELECT * FROM users")) == 1
        assert run_sql(second_client, "SELECT * FROM users") == []
    assert first.state.database_path != second.state.database_path


def test_database_is_created_for_a_fresh_path(tmp_path):
    path = tmp_path / "brand_new.db"
    assert not path.exists()
    with TestClient(create_app(path)):
        pass
    assert path.exists()


def test_creating_tables_again_keeps_existing_data(client):
    sign_up(client)
    initialize_database(client.app.state.database_path)
    assert len(run_sql(client, "SELECT * FROM users")) == 1


# ---------- Signup ----------

def test_signup_form_has_both_password_fields(client):
    page = client.get("/create_user").text
    assert 'name="username"' in page
    assert 'name="password"' in page
    assert 'name="confirm"' in page
    assert page.count('type="password"') == 2


def test_signup_works_with_matching_passwords(client):
    response = sign_up(client, "sam", "secret", "secret")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert run_sql(client, "SELECT username FROM users") == [("sam",)]
    assert log_in(client).status_code == 303


def test_signup_rejects_mismatched_passwords(client):
    response = sign_up(client, "sam", "secret", "different")
    assert response.status_code == 400
    assert "do not match" in response.text
    assert run_sql(client, "SELECT * FROM users") == []
    assert log_in(client, "sam", "secret").status_code == 400


def test_signup_rejects_missing_confirmation(client):
    response = sign_up(client, "sam", "secret", "")
    assert response.status_code == 400
    assert run_sql(client, "SELECT * FROM users") == []


def test_signup_rejects_empty_fields(client):
    assert sign_up(client, "", "secret").status_code == 400
    assert sign_up(client, "sam", "").status_code == 400
    assert sign_up(client, "   ", "secret").status_code == 400
    assert run_sql(client, "SELECT * FROM users") == []


def test_signup_rejects_long_username(client):
    assert sign_up(client, "a" * 31, "secret").status_code == 400
    assert run_sql(client, "SELECT * FROM users") == []


def test_signup_rejects_duplicate_username(client):
    sign_up(client, "sam", "secret")
    response = sign_up(client, "sam", "other")
    assert response.status_code == 400
    assert "already taken" in response.text
    assert len(run_sql(client, "SELECT * FROM users")) == 1
    assert log_in(client, "sam", "secret").status_code == 303
    assert log_in(client, "sam", "other").status_code == 400


def test_passwords_are_hashed_with_unique_salts(client):
    sign_up(client, "sam", "secret")
    sign_up(client, "pat", "secret")
    saved = [row[0] for row in run_sql(client, "SELECT password FROM users ORDER BY id")]
    for password in saved:
        assert "secret" not in password
        salt, digest = password.split("$")
        assert len(salt) == 32
        assert len(digest) == 64
    assert saved[0] != saved[1]


def test_same_username_works_in_a_new_test(client):
    # If databases were shared between tests, this would fail as a duplicate.
    assert sign_up(client, "sam", "secret").status_code == 303


# ---------- Login and logout ----------

def test_login_works(client):
    sign_up(client)
    response = log_in(client)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert "Logged in as sam" in client.get("/").text


def test_login_hides_the_password(client):
    assert 'type="password"' in client.get("/login").text


def test_login_rejects_wrong_password(client):
    sign_up(client)
    response = log_in(client, "sam", "wrong")
    assert response.status_code == 400
    assert "Wrong username or password" in response.text
    assert "Logged in as" not in client.get("/").text


def test_login_rejects_unknown_user(client):
    response = log_in(client, "nobody", "secret")
    assert response.status_code == 400
    assert "Wrong username or password" in response.text


def test_menu_changes_with_login_state(client):
    page = client.get("/").text
    assert 'href="/login"' in page and 'href="/logout"' not in page
    make_user_and_log_in(client)
    page = client.get("/").text
    assert 'href="/logout"' in page and 'href="/login"' not in page
    client.get("/logout")
    page = client.get("/").text
    assert 'href="/login"' in page and 'href="/logout"' not in page


def test_logout(client):
    make_user_and_log_in(client)
    response = client.get("/logout", follow_redirects=False)
    assert response.status_code == 303
    assert "Logged in as" not in client.get("/").text
    assert post_message(client, "after logout").status_code == 303
    assert run_sql(client, "SELECT * FROM messages") == []


def test_stale_session_is_treated_as_logged_out(client):
    make_user_and_log_in(client)
    run_sql(client, "DELETE FROM users")
    assert client.get("/").status_code == 200
    assert "Logged in as" not in client.get("/").text
    assert post_message(client, "ghost post").headers["location"] == "/login"


# ---------- Creating messages ----------

def test_post_requires_login(client):
    response = post_message(client, "hello")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert run_sql(client, "SELECT * FROM messages") == []
    assert "hello" not in client.get("/").text


def test_create_message_page_requires_login(client):
    response = client.get("/create_message", follow_redirects=False)
    assert response.headers["location"] == "/login"


def test_post_works_and_shows_author(client):
    make_user_and_log_in(client)
    response = post_message(client, "hello world")
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    page = client.get("/").text
    assert "hello world" in page
    assert "Posted by sam" in page
    assert '<time datetime="' in page
    assert run_sql(client, "SELECT message FROM messages") == [("hello world",)]


def test_feed_shows_newest_message_first(client):
    make_user_and_log_in(client)
    post_message(client, "first message")
    post_message(client, "second message")
    page = client.get("/").text
    assert page.index("second message") < page.index("first message")


def test_post_rejects_empty_message(client):
    make_user_and_log_in(client)
    assert post_message(client, "   ").status_code == 400
    assert run_sql(client, "SELECT * FROM messages") == []


def test_post_rejects_long_message(client):
    make_user_and_log_in(client)
    assert post_message(client, "a" * 501).status_code == 400
    assert post_message(client, "a" * 500).status_code == 303


def test_quoted_text_is_shown_as_typed(client):
    make_user_and_log_in(client)
    text = 'What\'s the plan for "Friday"?'
    post_message(client, text)
    assert text in html.unescape(client.get("/").text)


# ---------- SQL injection ----------

def test_sql_injection_in_login(client):
    sign_up(client, "sam", "secret")
    attacks = [
        ("' OR '1'='1", "' OR '1'='1"),
        ("sam' --", "anything"),
        ("sam'; DROP TABLE users; --", "secret"),
        ("sam", "' OR '1'='1"),
    ]
    for username, password in attacks:
        assert log_in(client, username, password).status_code == 400
        assert "Logged in as" not in client.get("/").text
    assert run_sql(client, "SELECT username FROM users") == [("sam",)]
    assert log_in(client, "sam", "secret").status_code == 303
    assert "Logged in as sam" in client.get("/").text


def test_sql_injection_in_signup(client):
    sign_up(client, "sam", "secret")
    evil = "x'); DROP TABLE messages; --"
    assert sign_up(client, evil, "evilpass").status_code == 303
    assert run_sql(client, "SELECT username FROM users ORDER BY id") == [("sam",), (evil,)]
    run_sql(client, "SELECT * FROM messages")
    assert log_in(client, "sam", "secret").status_code == 303
    client.get("/logout")
    assert log_in(client, evil, "evilpass").status_code == 303


def test_sql_injection_in_message(client):
    make_user_and_log_in(client)
    evil = "'); DROP TABLE users; --"
    assert post_message(client, evil).status_code == 303
    assert run_sql(client, "SELECT message FROM messages") == [(evil,)]
    assert len(run_sql(client, "SELECT * FROM users")) == 1
    client.get("/logout")
    assert log_in(client).status_code == 303


def test_sql_injection_in_search(client):
    make_user_and_log_in(client)
    post_message(client, "hello world")
    attacks = ["' OR 1=1 --", "%' OR '1'='1", "'; DROP TABLE messages; --", '" OR ""="']
    for attack in attacks:
        page = client.get("/", params={"q": attack}).text
        assert "No messages found." in page
        assert "hello world" not in page
    assert run_sql(client, "SELECT message FROM messages") == [("hello world",)]
    assert "hello world" in client.get("/", params={"q": "hello"}).text


# ---------- Search ----------

def test_search_finds_matching_messages(client):
    make_user_and_log_in(client)
    post_message(client, "I like apples")
    post_message(client, "I like bananas")
    page = client.get("/", params={"q": "apples"}).text
    assert "apples" in page
    assert "bananas" not in page


def test_search_with_no_results(client):
    make_user_and_log_in(client)
    post_message(client, "I like apples")
    page = client.get("/", params={"q": "zebra"}).text
    assert "No messages found." in page
    assert "apples" not in page


def test_search_text_stays_in_the_box(client):
    page = client.get("/", params={"q": "tea time"}).text
    assert 'value="tea time"' in page


def test_search_text_is_escaped(client):
    page = client.get("/", params={"q": '"><script>alert(1)</script>'}).text
    assert "<script>alert" not in page


def test_search_works_with_pagination(client):
    add_many_messages(client, 120, "apple post ")
    add_many_messages(client, 30, "banana post ")
    page1 = client.get("/", params={"q": "apple", "page": 1}).text
    page3 = client.get("/", params={"q": "apple", "page": 3}).text
    assert len(article_ids(page1)) == 50
    assert len(article_ids(page3)) == 20
    assert "banana" not in page1 and "banana" not in page3
    assert 'href="/?q=apple&page=2"' in page1
    assert 'value="apple"' in page3


# ---------- Pagination ----------

def test_pagination_shows_50_per_page_over_three_pages(client):
    add_many_messages(client, 120)
    page1 = client.get("/").text
    page2 = client.get("/", params={"page": 2}).text
    page3 = client.get("/", params={"page": 3}).text
    assert len(article_ids(page1)) == 50
    assert len(article_ids(page2)) == 50
    assert len(article_ids(page3)) == 20
    assert "Page 1 of 3" in page1 and "Page 3 of 3" in page3


def test_exactly_101_messages_make_three_pages(client):
    add_many_messages(client, 101)
    assert len(article_ids(client.get("/", params={"page": 3}).text)) == 1
    assert "Page 1 of 3" in client.get("/").text


def test_exactly_100_messages_make_two_pages(client):
    add_many_messages(client, 100)
    assert "Page 1 of 2" in client.get("/").text
    assert len(article_ids(client.get("/", params={"page": 2}).text)) == 50


def test_pages_do_not_repeat_or_skip_messages(client):
    add_many_messages(client, 120)
    everything = []
    for page_number in [1, 2, 3]:
        everything = everything + article_ids(client.get("/", params={"page": page_number}).text)
    assert len(everything) == 120
    assert len(set(everything)) == 120
    assert everything == [str(number) for number in range(120, 0, -1)]


def test_pagination_links(client):
    add_many_messages(client, 120)
    page1 = client.get("/").text
    page2 = client.get("/", params={"page": 2}).text
    page3 = client.get("/", params={"page": 3}).text
    assert "Next" in page1 and "Previous" not in page1
    assert "Next" in page2 and "Previous" in page2
    assert "Previous" in page3 and "Next" not in page3
    assert 'href="/?q=&page=2"' in page1
    assert 'href="/?q=&page=1"' in page2


def test_invalid_page_numbers_are_handled(client):
    add_many_messages(client, 120)
    for bad_page, expected in [("0", "Page 1 of 3"), ("-3", "Page 1 of 3"),
                               ("abc", "Page 1 of 3"), ("", "Page 1 of 3"),
                               ("999", "Page 3 of 3")]:
        response = client.get("/", params={"page": bad_page})
        assert response.status_code == 200
        assert expected in response.text


def test_empty_feed_has_one_page(client):
    page = client.get("/").text
    assert "Page 1 of 1" in page
    assert "No messages found." in page


# ---------- Markdown ----------

def test_markdown_bold_and_italic(client):
    make_user_and_log_in(client)
    post_message(client, "This is **bold** and *italic*")
    page = client.get("/").text
    assert "<strong>bold</strong>" in page
    assert "<em>italic</em>" in page


def test_markdown_heading(client):
    make_user_and_log_in(client)
    post_message(client, "# Big title")
    assert "<h1>Big title</h1>" in client.get("/").text


def test_markdown_link(client):
    make_user_and_log_in(client)
    post_message(client, "[CMC](https://example.com)")
    assert '<a href="https://example.com">CMC</a>' in client.get("/").text


def test_markdown_inline_code(client):
    make_user_and_log_in(client)
    post_message(client, "Use `print(1)` here")
    assert "<code>print(1)</code>" in client.get("/").text


def test_markdown_does_not_allow_raw_html(client):
    make_user_and_log_in(client)
    post_message(client, "<script>alert('hi')</script> <b>not bold</b> <img src=x onerror=alert(1)>")
    page = client.get("/").text
    assert "<script>alert" not in page
    assert "<b>not bold</b>" not in page
    assert "<img src=x" not in page
    assert "&lt;script&gt;" in page


def test_markdown_blocks_dangerous_links(client):
    make_user_and_log_in(client)
    post_message(client, "[one](javascript:alert(1)) [two](JAVASCRIPT:alert(2)) [three](data:text/html,hi)")
    page = client.get("/").text
    assert 'href="javascript' not in page.lower()
    assert 'href="data:' not in page.lower()


def test_ordinary_text_stays_readable(client):
    make_user_and_log_in(client)
    post_message(client, "Lunch at noon, see you there")
    assert "<p>Lunch at noon, see you there</p>" in client.get("/").text


def test_username_is_escaped(client):
    sign_up(client, "<b>bob</b>", "secret")
    log_in(client, "<b>bob</b>", "secret")
    post_message(client, "hi")
    page = client.get("/").text
    assert "<b>bob</b>" not in page
    assert "&lt;b&gt;bob&lt;/b&gt;" in page


# ---------- Sample data ----------

def test_seed_adds_at_least_101_messages_and_hashes_passwords(tmp_path):
    path = tmp_path / "seeded.db"
    seed.add_sample_data(path)
    db = sqlite3.connect(path)
    assert db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] >= 101
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 3
    for (saved_password,) in db.execute("SELECT password FROM users"):
        assert "$" in saved_password
        assert saved_password not in ["acorn", "thistle", "poppy"]
    db.close()


def test_seed_can_run_twice_without_duplicates(tmp_path):
    path = tmp_path / "seeded.db"
    seed.add_sample_data(path)
    seed.add_sample_data(path)
    db = sqlite3.connect(path)
    assert db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 101
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 3
    db.close()


def test_seed_keeps_existing_data(tmp_path):
    app = create_app(tmp_path / "seeded.db")
    with TestClient(app) as client:
        make_user_and_log_in(client)
        post_message(client, "my own post")
    seed.add_sample_data(tmp_path / "seeded.db")
    db = sqlite3.connect(tmp_path / "seeded.db")
    assert db.execute("SELECT username FROM users WHERE username = 'sam'").fetchone() is not None
    assert db.execute("SELECT message FROM messages WHERE message = 'my own post'").fetchone() is not None
    assert db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 101
    db.close()


def test_seeded_database_shows_three_pages_and_demo_login_works(tmp_path):
    seed.add_sample_data(tmp_path / "seeded.db")
    with TestClient(create_app(tmp_path / "seeded.db")) as client:
        assert len(article_ids(client.get("/").text)) == 50
        assert len(article_ids(client.get("/", params={"page": 2}).text)) == 50
        assert len(article_ids(client.get("/", params={"page": 3}).text)) == 1
        assert log_in(client, "quail", "acorn").status_code == 303
        post_message(client, "newest post")
        assert client.get("/").text.index("newest post") < client.get("/").text.index("Anyone up for")
