import pytest
from fastapi import HTTPException

from apps.api import repositories as repo

ERROR = 'SQLSTATE 42703: column "discount_code" of relation "orders" does not exist'


def test_bundled_inspection_cites_real_files():
    result = repo.inspect(repo.Request(repository="bundled", error=ERROR))
    assert result["revision"] == "bundled"
    assert result["table"] == "demo.orders"
    assert result["missing"] == "discount_code"
    assert result["writer"]["line"] == 1
    assert "CREATE TABLE" in result["schema"]["excerpt"]
    assert "discount_code" not in result["schema_columns"]


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/a/b",
        "https://github.com.evil.test/a/b",
        "https://user@github.com/a/b",
        "https://github.com/a/b?token=x",
        "https://github.com/a/b/tree/main",
        "https://127.0.0.1/a/b",
        "https://github.com/a/..",
    ],
)
def test_rejects_non_repository_urls(url):
    with pytest.raises(HTTPException) as exc:
        repo.repo_name(url)
    assert exc.value.status_code == 422


def test_public_url_normalization():
    assert repo.repo_name("https://github.com/owner/project.git") == "owner/project"


def test_no_guessing_from_unrelated_or_commented_sql():
    files = {
        "schema.sql": "CREATE TABLE orders (id integer);",
        "writer.sql": "-- INSERT INTO orders (discount_code) VALUES (1);",
    }
    with pytest.raises(HTTPException):
        repo.locate(files, ERROR)
    files["writer.sql"] = "INSERT INTO orders (discount_code) VALUES (1);"
    with pytest.raises(HTTPException):
        repo.locate(files, ERROR.replace('"orders"', '"other"'))


def test_pinned_remote_snapshot(monkeypatch):
    sha = "a" * 40
    calls = []
    monkeypatch.setattr(
        repo,
        "snapshot",
        lambda name, revision: (
            calls.append((name, revision))
            or {
                "schema.sql": "CREATE TABLE orders (id integer);",
                "insert.sql": "INSERT INTO orders (id, code) VALUES (1, 'x');",
            }
        ),
    )
    result = repo.inspect(
        repo.Request(
            repository="https://github.com/owner/project",
            revision=sha,
            error='column "code" does not exist',
        )
    )
    assert calls == [("owner/project", sha)]
    assert result["revision"] == sha


def test_rejects_unrecognized_error():
    with pytest.raises(HTTPException):
        repo.inspect(repo.Request(repository="bundled", error="connection timeout"))


@pytest.mark.parametrize(
    "paths",
    [
        ["../secret.sql", "schema.sql"],
        ["/etc/passwd", "schema.sql"],
        ["a.sql", "a.sql"],
        ["a.sql?token=x", "schema.sql"],
    ],
)
def test_direct_paths_are_restricted(paths):
    with pytest.raises(HTTPException) as exc:
        repo.direct_sources("https://github.com/owner/project", "a" * 40, paths)
    assert exc.value.status_code == 422


def test_direct_inspection_uses_pinned_files(monkeypatch):
    calls = []

    def read(name, revision, paths):
        calls.append((name, revision, paths))
        return {
            "schema.sql": "CREATE TABLE orders (id integer);",
            "insert.sql": "INSERT INTO orders (id, code) VALUES (1, 'x');",
        }

    monkeypatch.setattr(repo, "raw_snapshot", read)
    result = repo.inspect(
        repo.Request(
            repository="https://github.com/owner/project",
            revision="a" * 40,
            files=["insert.sql", "schema.sql"],
            error='column "code" does not exist',
        )
    )
    assert calls == [("owner/project", "a" * 40, ("insert.sql", "schema.sql"))]
    assert result["missing"] == "code"
