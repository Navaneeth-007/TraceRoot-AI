"""Read-only SQL investigation. Remote code is never executed."""

import base64
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = "bundled"
SAMPLE_FILES = (
    "fixtures/schema-regression/001_orders.sql",
    "fixtures/schema-regression/insert_order.sql",
)
IDENT = r"[a-z_][a-z0-9_]{0,62}"
INSERT = re.compile(rf"\bINSERT\s+INTO\s+((?:{IDENT}\.)?{IDENT})\s*\(([^()]{{1,600}})\)", re.I)
CREATE = re.compile(
    rf"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?((?:{IDENT}\.)?{IDENT})\s*\(", re.I
)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    repository: str = Field(max_length=220)
    error: str = Field(min_length=1, max_length=1500)
    revision: str | None = Field(default=None, max_length=40)
    column_type: Literal["text", "integer", "boolean"] = "text"
    files: list[str] | None = Field(default=None, min_length=2, max_length=2)


def repo_name(value: str) -> str:
    try:
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc != "github.com" or url.query or url.fragment:
            raise ValueError
        match = re.fullmatch(
            r"/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})/?", url.path
        )
        if not match:
            raise ValueError
        owner, repo = match.groups()
        repo = repo.removesuffix(".git")
        if repo in ("", ".", ".."):
            raise ValueError
        return owner + "/" + repo
    except ValueError as exc:
        raise HTTPException(422, "Use a public https://github.com/owner/repository URL.") from exc


def github_json(client: httpx.Client, path: str, limit: int = 1_000_000):
    try:
        with client.stream(
            "GET",
            "https://api.github.com" + path,
            headers={"Accept": "application/vnd.github+json", "Accept-Encoding": "identity"},
        ) as response:
            if response.status_code in (403, 429):
                raise HTTPException(
                    503, "GitHub read limit reached. Try the bundled sample or retry later."
                )
            if response.status_code == 404:
                raise HTTPException(404, "Public repository or revision not found.")
            if (
                response.status_code != 200
                or response.headers.get("content-encoding", "identity") != "identity"
            ):
                raise HTTPException(502, "GitHub could not serve this source.")
            data = bytearray()
            for chunk in response.iter_bytes():
                if len(data) + len(chunk) > limit:
                    raise HTTPException(422, "Repository response exceeds the inspection limit.")
                data.extend(chunk)
            return json.loads(data)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "GitHub could not be reached or returned invalid data.") from exc


def direct_sources(repository: str, revision: str | None, paths: list[str]):
    name = repo_name(repository)
    if not revision or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise HTTPException(422, "Enter a full 40-character commit SHA for direct file inspection.")
    if len(set(paths)) != 2 or any(
        len(path) > 200
        or not re.fullmatch(
            r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*\.sql", path
        )
        or any(part in (".", "..") for part in path.split("/"))
        for path in paths
    ):
        raise HTTPException(422, "Enter two distinct relative SQL file paths.")
    return revision, raw_snapshot(name, revision, tuple(paths))


@lru_cache(maxsize=32)
def raw_snapshot(name: str, revision: str, paths: tuple[str, str]):
    consume_remote_budget()
    files = {}
    try:
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
            for path in paths:
                url = f"https://raw.githubusercontent.com/{name}/{revision}/{path}"
                with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
                    if response.status_code == 404:
                        raise HTTPException(
                            404, "SQL file or commit not found in the public repository."
                        )
                    if response.status_code in (403, 429):
                        raise HTTPException(503, "GitHub file reads are temporarily limited.")
                    if (
                        response.status_code != 200
                        or response.headers.get("content-encoding", "identity") != "identity"
                    ):
                        raise HTTPException(502, "GitHub could not serve the SQL file.")
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        if len(data) + len(chunk) > 65536:
                            raise HTTPException(422, "SQL files must be at most 64 KiB.")
                        data.extend(chunk)
                    files[path] = data.decode("utf-8")
    except (httpx.HTTPError, UnicodeError) as exc:
        raise HTTPException(502, "GitHub SQL files could not be read.") from exc
    return files


def sources(repository: str, revision: str | None):
    if repository == SAMPLE:
        if revision not in (None, "bundled"):
            raise HTTPException(422, "Invalid bundled revision.")
        return "bundled", {p: (ROOT / p).read_text() for p in SAMPLE_FILES}
    name = repo_name(repository)
    if revision is not None and not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise HTTPException(422, "Revision must be a full commit SHA.")
    if revision is None:
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
            commit = github_json(client, f"/repos/{name}/commits/HEAD")
        revision = commit.get("sha", "")
        if not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise HTTPException(502, "Invalid GitHub commit response.")
    return revision, snapshot(name, revision)


_remote_lock = Lock()
_remote_minute = -1
_remote_count = 0


def consume_remote_budget():
    global _remote_minute, _remote_count
    with _remote_lock:
        minute = int(monotonic() // 60)
        if minute != _remote_minute:
            _remote_minute, _remote_count = minute, 0
        if _remote_count >= 6:
            raise HTTPException(429, "Repository read limit reached. Retry in a minute.")
        _remote_count += 1


@lru_cache(maxsize=16)
def snapshot(name: str, sha: str):
    consume_remote_budget()
    with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
        tree = github_json(client, f"/repos/{name}/git/trees/{sha}?recursive=1", 8_000_000)
        if tree.get("truncated"):
            raise HTTPException(422, "Repository tree is too large to inspect.")
        candidates = [
            entry
            for entry in tree.get("tree", [])
            if entry.get("type") == "blob"
            and entry.get("mode") == "100644"
            and entry.get("path", "").lower().endswith(".sql")
            and 0 < entry.get("size", 0) <= 65536
            and re.fullmatch(r"[a-f0-9]{40}", entry.get("sha", ""))
        ]
        if len(candidates) > 12:
            raise HTTPException(
                422, "This inspector supports repositories with up to 12 SQL files."
            )
        files = {}
        for entry in candidates:
            blob = github_json(client, f"/repos/{name}/git/blobs/{entry['sha']}", 110_000)
            try:
                if blob.get("encoding") != "base64":
                    raise ValueError
                files[entry["path"]] = base64.b64decode(blob["content"]).decode("utf-8")
            except (ValueError, KeyError, UnicodeError) as exc:
                raise HTTPException(502, "Invalid SQL source response.") from exc
        return files


def locate(files: dict[str, str], error: str):
    if "42703" not in error and "does not exist" not in error.lower():
        raise HTTPException(422, "This inspector supports PostgreSQL undefined-column errors.")
    # Match only simple unquoted identifiers. Never interpret the log as code.
    column = re.search(r'column\s+"?(' + IDENT + r')"?', error, re.I)
    if not column:
        raise HTTPException(
            422, 'Include a column name, for example column "discount_code" does not exist.'
        )
    missing = column.group(1).lower()
    inserts = []
    tables = []
    for path, content in files.items():
        # Mask comments and string literals while keeping source offsets intact.
        masked = re.sub(
            r"--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'",
            lambda m: re.sub(r"[^\n]", " ", m.group()),
            content,
        )
        for match in INSERT.finditer(masked):
            cols = [c.strip().lower() for c in match.group(2).split(",")]
            if (
                len(cols) <= 64
                and len(set(cols)) == len(cols)
                and all(re.fullmatch(IDENT, c) for c in cols)
                and missing in cols
            ):
                inserts.append((match.group(1).lower(), cols, path, match.start()))
        for match in CREATE.finditer(masked):
            depth, end = 1, match.end()
            while end < min(len(masked), match.end() + 4000) and depth:
                depth += (masked[end] == "(") - (masked[end] == ")")
                end += 1
            if depth:
                continue
            definition = masked[match.end() : end - 1]
            # Ignore commas inside type parameters and expressions.
            parts, start, depth = [], 0, 0
            for i, char in enumerate(definition):
                depth += (char == "(") - (char == ")")
                if char == "," and depth == 0:
                    parts.append(definition[start:i])
                    start = i + 1
            parts.append(definition[start:])
            cols = [
                m.group(1).lower()
                for part in parts
                if (m := re.match(rf"\s*({IDENT})\s+[a-z]", part, re.I))
                and m.group(1).lower()
                not in ("primary", "foreign", "unique", "check", "constraint")
            ]
            if cols and len(cols) <= 64 and len(set(cols)) == len(cols):
                tables.append((match.group(1).lower(), cols, path, match.start()))
    matches = [
        (ins, tab)
        for ins in inserts
        for tab in tables
        if ins[0] == tab[0] and missing not in tab[1]
    ]
    if len(matches) != 1:
        raise HTTPException(
            422, "No unique simple INSERT / CREATE TABLE mismatch found in the inspected SQL files."
        )
    ins, tab = matches[0]
    relation = re.search(r'relation\s+"?(' + IDENT + r')"?', error, re.I)
    if relation and relation.group(1).lower() != ins[0].split(".")[-1]:
        raise HTTPException(422, "The error relation does not match the SQL table.")
    return missing, ins, tab


def inspect(request: Request):
    if request.files is not None:
        revision, files = direct_sources(request.repository, request.revision, request.files)
    else:
        revision, files = sources(request.repository, request.revision)
    missing, ins, tab = locate(files, request.error)

    def cite(entry):
        _, _, path, offset = entry
        content = files[path]
        line = content.count("\n", 0, offset) + 1
        return {
            "path": path,
            "line": line,
            "excerpt": "\n".join(content.splitlines()[line - 1 : line + 7])[:900],
            "sha256": hashlib.sha256(content.encode()).hexdigest(),
        }

    return {
        "revision": revision,
        "table": ins[0],
        "missing": missing,
        "insert_columns": ins[1],
        "schema_columns": tab[1],
        "writer": cite(ins),
        "schema": cite(tab),
        "finding": f"The INSERT references {missing}, which is absent from the matching CREATE TABLE.",
    }


def validate(request: Request, engine: Engine):
    if engine.dialect.name != "postgresql":
        raise HTTPException(503, "PostgreSQL validation is unavailable.")
    result = inspect(request)
    quote = engine.dialect.identifier_preparer.quote_identifier
    missing = result["missing"]
    # Build a minimal disposable model from validated identifiers. No remote SQL is executed.
    table = '"traceroot_check"'
    cols = ", ".join(quote(c) + " text" for c in result["schema_columns"])
    insert_cols = ", ".join(quote(c) for c in result["insert_columns"])
    values = ", ".join("NULL" for _ in result["insert_columns"])
    with engine.connect() as conn:
        conn.exec_driver_sql(f"CREATE TEMP TABLE {table} ({cols}) ON COMMIT DROP")
        try:
            with conn.begin_nested():
                conn.exec_driver_sql(f"INSERT INTO {table} ({insert_cols}) VALUES ({values})")
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) != "42703":
                raise HTTPException(422, "The isolated failure did not match.") from exc
        else:
            raise HTTPException(422, "The isolated failure did not reproduce.")
        conn.exec_driver_sql(
            f"ALTER TABLE {table} ADD COLUMN {quote(missing)} {request.column_type}"
        )
        conn.exec_driver_sql(f"INSERT INTO {table} ({insert_cols}) VALUES ({values})")
        conn.rollback()
    target = ".".join(quote(part) for part in result["table"].split("."))
    result["patch"] = f"ALTER TABLE {target} ADD COLUMN {quote(missing)} {request.column_type};"
    result["validation"] = (
        "PostgreSQL temporary table reproduced 42703, then accepted the INSERT after adding the column."
    )
    return result
