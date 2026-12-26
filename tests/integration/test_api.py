import asyncio
import json
from uuid import uuid4

import httpx
import orders
import pytest
from alembic import command
from alembic.config import Config
from psycopg.errors import UndefinedColumn
from sqlalchemy import create_engine
from sqlalchemy.exc import ProgrammingError

from apps.api.investigator import ORDER
from apps.api.main import create_app


def call(app, method, path, **kwargs):
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(request())


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/test.sqlite"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    db = create_engine(url)
    yield db
    db.dispose()


def test_replay_persists_verified_fixture_response(database, monkeypatch):
    # Simulate the PostgreSQL driver boundary. Real SQL is exercised separately.
    class BrokenDatabase:
        def begin(self):
            raise ProgrammingError(
                "insert", {}, UndefinedColumn('column "discount_code" does not exist')
            )

        def get_columns(self, table, schema):
            assert (table, schema) == ("orders", "demo")
            return [{"name": key} for key in ("id", "customer_id", "created_at")]

    monkeypatch.setattr(orders, "inspect", lambda db: db)
    monkeypatch.setattr(orders, "engine", BrokenDatabase())

    def target(request):
        assert request.url.path == "/orders"
        assert json.loads(request.content) == ORDER
        reply = call(orders.app, "POST", "/orders", json=ORDER)
        assert reply.status_code == 500
        return httpx.Response(reply.status_code, content=reply.content)

    app = create_app(database, httpx.MockTransport(target))
    assert call(app, "GET", "/api/health").status_code == 200
    assert call(app, "GET", "/api/incidents").json() == []
    first = call(app, "POST", "/api/demo")
    assert first.status_code == 201, first.text
    detail = first.json()
    assert detail["status"] == "OPEN"
    assert "orders.discount_code" in detail["investigation"]["finding"]
    assert len(detail["investigation"]["evidence"]) == 4
    assert "42703" in first.text and "DEMO10" not in first.text
    second = call(app, "POST", "/api/demo").json()
    assert second["id"] != detail["id"]
    restarted = create_app(database)
    assert call(restarted, "GET", "/api/incidents/" + detail["id"]).json() == detail
    rows = call(restarted, "GET", "/api/incidents?limit=1").json()
    assert len(rows) == 1 and rows[0]["id"] == second["id"]
    assert "investigation" not in rows[0]


@pytest.mark.parametrize(("status", "expected"), [(201, 409), (500, 502), (503, 502), (None, 502)])
def test_no_write_on_other_outcomes(database, status, expected):
    def respond(request):
        if status is None:
            raise httpx.ConnectTimeout("secret")
        return httpx.Response(status, text="secret")

    app = create_app(database, httpx.MockTransport(respond))
    result = call(app, "POST", "/api/demo")
    assert result.status_code == expected and "secret" not in result.text
    assert call(app, "GET", "/api/incidents").json() == []


def test_bad_requests(database, monkeypatch):
    monkeypatch.setattr(orders, "engine", database)
    app = create_app(database)
    assert call(app, "GET", f"/api/incidents/{uuid4()}").status_code == 404
    assert call(app, "GET", "/api/incidents/no").status_code == 422
    assert call(app, "GET", "/api/incidents?limit=101").status_code == 422
    assert call(orders.app, "POST", "/orders", json=ORDER | {"quantity": 0}).status_code == 422


def test_unmigrated_store_is_not_ready():
    app = create_app(create_engine("sqlite://"))
    assert call(app, "GET", "/api/health").status_code == 503


def test_corrected_control_accepts_identical_order(monkeypatch):
    from sqlalchemy.pool import StaticPool

    control = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    with control.begin() as conn:
        conn.exec_driver_sql("ATTACH DATABASE ':memory:' AS demo")
        conn.exec_driver_sql(
            "CREATE TABLE demo.orders(id INTEGER PRIMARY KEY, customer_id int, discount_code text)"
        )
        conn.exec_driver_sql("CREATE TABLE demo.order_items(order_id int, sku text, quantity int)")
    monkeypatch.setattr(orders, "engine", control)
    reply = call(orders.app, "POST", "/orders", json=ORDER)
    assert reply.status_code == 201
    with control.connect() as conn:
        row = conn.exec_driver_sql(
            "SELECT id, discount_code, sku, quantity FROM demo.orders JOIN demo.order_items ON id = order_id"
        ).one()
        assert tuple(row) == (
            reply.json()["id"],
            ORDER["discount_code"],
            ORDER["sku"],
            ORDER["quantity"],
        )
    control.dispose()


def test_migration_roundtrip(database):
    from sqlalchemy import inspect

    config = Config("alembic.ini")
    command.check(config)
    command.downgrade(config, "base")
    assert not inspect(database).has_table("incidents")
    command.upgrade(config, "head")
    assert inspect(database).has_table("investigations")


def contract_target(request):
    reply = call(orders.app, "POST", request.url.path)
    return httpx.Response(reply.status_code, content=reply.content)


@pytest.mark.parametrize("case", ["configuration", "dependency"])
def test_contract_replay_and_signal(database, case):
    app = create_app(database, httpx.MockTransport(contract_target))
    for path, body in [
        (f"/api/demo?case={case}", None),
        ("/api/signals", {"case": case, "service": "orders-api", "status": 500}),
    ]:
        reply = call(app, "POST", path, json=body)
        assert reply.status_code == 201
        lead, *others = reply.json()["hypotheses"]
        assert lead["case"] == case and lead["refs"] == [1, 2, 3, 4]
        assert all(h["refs"] == [1] for h in others)


@pytest.mark.parametrize(
    "body",
    [
        {"timeout_ms": False, "component": "checkout", "error": "greater_than"},
        {"secret": "private"},
        "a" * 5000,
    ],
)
def test_untrusted_telemetry(database, body):
    app = create_app(database, httpx.MockTransport(lambda r: httpx.Response(500, json=body)))
    invalid = call(
        app,
        "POST",
        "/api/signals",
        json={"case": "configuration", "service": "orders-api", "status": 500, "log": "private"},
    )
    assert invalid.status_code == 422 and "private" not in invalid.text
    assert call(app, "POST", "/api/demo?case=configuration").status_code == 502
    assert call(app, "GET", "/api/incidents").json() == []


def scenario_app(database):
    def respond(request):
        if request.url.path == "/orders":
            return httpx.Response(
                500,
                json={
                    "sqlstate": "42703",
                    "field": "discount_code",
                    "table": "orders",
                    "columns": ["id", "customer_id", "created_at"],
                },
            )
        return contract_target(request)

    return create_app(database, httpx.MockTransport(respond))


@pytest.mark.parametrize("case", ["schema", "configuration", "dependency"])
@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_proof_and_single_review(database, case, decision):
    app = scenario_app(database)
    original = call(app, "POST", f"/api/demo?case={case}").json()
    url = "/api/incidents/" + original["id"]
    body = {"action": decision, "digest": "stale"}
    assert call(app, "POST", url + "/review", json=body).status_code == 409
    proof = call(app, "POST", url + "/validate").json()["events"][-1]
    assert proof["kind"] == "verified"
    assert proof["payload"]["case"] == case
    assert "+++ b/" in proof["payload"]["diff"]
    assert call(app, "POST", url + "/validate").status_code == 409
    assert call(app, "POST", url + "/review", json=body).status_code == 409
    body["digest"] = proof["payload"]["digest"]
    reviewed = call(app, "POST", url + "/review", json=body).json()
    assert reviewed["investigation"] == original["investigation"]
    assert reviewed["events"][-1]["kind"] == decision
    assert call(app, "POST", url + "/review", json=body).status_code == 409
    assert call(create_app(database), "GET", url).json() == reviewed


def test_tamper_detected(database):
    app = scenario_app(database)
    record = call(app, "POST", "/api/demo").json()
    with database.begin() as conn:
        conn.exec_driver_sql("UPDATE events SET kind='approved'")
    assert call(app, "GET", "/api/incidents/" + record["id"]).status_code == 409


def test_no_proposal_without_red_control(database, monkeypatch):
    from fixtures.contracts import checks

    app = scenario_app(database)
    incident = call(app, "POST", "/api/demo?case=dependency").json()
    monkeypatch.setattr(checks, "load", lambda case: {"keyword": "pattern"})
    url = "/api/incidents/" + incident["id"]
    blocked = call(app, "POST", url + "/validate").json()
    assert blocked["events"][-1]["kind"] == "blocked"
    assert "diff" not in blocked["events"][-1]["payload"]


def test_operator_and_draft_boundary(database, monkeypatch):
    import base64
    from pathlib import Path

    from scripts import remediate

    app = scenario_app(database)
    item = call(app, "POST", "/api/demo?case=dependency").json()
    url = "/api/incidents/" + item["id"]
    data = {"replacement": "pattern", "refs": [1, 2, 3, 4]}

    def fake_codex(args, **kwargs):
        assert "read-only" in args and "removed-kwargs" in kwargs["input"]
        assert "TRACEROOT_GITHUB_TOKEN" not in kwargs["env"]
        Path(args[args.index("-o") + 1]).write_text(json.dumps(data))

    monkeypatch.setenv("TRACEROOT_GITHUB_TOKEN", "private")
    monkeypatch.setattr(remediate.subprocess, "run", fake_codex)
    proposal = remediate.propose(item)
    for change in ({"refs": [1]}, {"replacement": "untrusted"}):
        response = call(app, "POST", url + "/validate", json=data | change)
        assert response.status_code == 409 and "untrusted" not in response.text
    verified = call(app, "POST", url + "/validate", json=proposal).json()
    proof = verified["events"][-1]["payload"]
    assert proof["origin"] == "supplied"
    approved = call(
        app, "POST", url + "/review", json={"action": "approved", "digest": proof["digest"]}
    ).json()
    writes = []
    head = "base"
    stale = False

    def github(req):
        prefix = "/repos/" + remediate.REPO
        assert req.url.path.startswith(prefix)
        path = req.url.path[len(prefix) :]
        if path == "/commits/main":
            return httpx.Response(200, json={"sha": head, "commit": {"tree": {"sha": "tree"}}})
        if path.startswith("/contents/"):
            assert req.url.params["ref"] == head
            content = b"changed" if stale else Path(path[10:]).read_bytes()
            return httpx.Response(
                200, json={"type": "file", "content": base64.b64encode(content).decode()}
            )
        assert req.method == "POST"
        writes.append((path, json.loads(req.content)))
        return httpx.Response(201, json={"sha": "created", "html_url": "draft"})

    with httpx.Client(
        base_url="https://api.github.com/repos/" + remediate.REPO,
        transport=httpx.MockTransport(github),
    ) as gh:
        with pytest.raises(ValueError):
            remediate.prepare(verified, gh)
        stale = True
        with pytest.raises(ValueError):
            remediate.prepare(approved, gh)
        stale = False
        plan = remediate.prepare(approved, gh)
        with pytest.raises(ValueError):
            remediate.publish(plan, gh, "wrong")
        head = "new"
        with pytest.raises(ValueError):
            remediate.publish(plan, gh, plan["token"])
        assert not writes
        head = "base"
        assert remediate.publish(plan, gh, plan["token"]) == "draft"
        assert [p for p, _ in writes] == ["/git/trees", "/git/commits", "/git/refs", "/pulls"]
        assert writes[2][1]["ref"] == "refs/heads/traceroot/" + item["id"]
        assert writes[3][1]["draft"] is True


def test_public_demo_isolates_history_and_binds_review(database):
    app = create_app(database, httpx.MockTransport(contract_target), public=True)
    first = {"X-TraceRoot-Session": "a" * 64}
    second = {"X-TraceRoot-Session": "b" * 64}
    assert call(app, "GET", "/api/health").status_code == 200
    assert call(app, "GET", "/api/incidents").status_code == 403
    assert call(app, "POST", "/api/signals", headers=first).status_code == 404
    assert (
        call(app, "POST", "/api/demo", headers=first | {"sec-fetch-site": "cross-site"}).status_code
        == 403
    )
    response = call(app, "POST", "/api/demo?case=dependency", headers=first)
    assert response.status_code == 201 and first["X-TraceRoot-Session"] not in response.text
    assert response.headers["cache-control"] == "no-store"
    url = "/api/incidents/" + response.json()["id"]
    assert call(app, "GET", "/api/incidents", headers=second).json() == []
    assert (
        call(app, "GET", "/api/incidents", headers=first).json()[0]["id"] == response.json()["id"]
    )
    assert call(create_app(database), "GET", "/api/incidents").json() == []
    assert call(app, "GET", url, headers=second).status_code == 404
    assert call(app, "POST", url + "/validate", headers=second).status_code == 404
    assert (
        call(
            app, "POST", url + "/validate", headers=first, json={"replacement": "pattern"}
        ).status_code
        == 400
    )
    proof = call(app, "POST", url + "/validate", headers=first).json()["events"][-1]["payload"]
    decision = {"action": "approved", "digest": proof["digest"]}
    assert call(app, "POST", url + "/review", headers=second, json=decision).status_code == 404
    assert call(app, "POST", url + "/review", headers=first, json=decision).status_code == 200


def test_public_demo_expires_only_temporary_runs(database):
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from apps.api.public import prune

    headers = {"X-TraceRoot-Session": "a" * 64}
    for public in (True, False):
        app = create_app(database, httpx.MockTransport(contract_target), public=public)
        assert call(app, "POST", "/api/demo?case=configuration", headers=headers).status_code == 201
    with Session(database) as session:
        session.execute(text("UPDATE incidents SET created_at = '2000-01-01 00:00:00'"))
        prune(session)
        for table in ("incidents", "investigations", "events"):
            assert session.scalar(text(f"SELECT count(*) FROM {table}")) == 1
        assert session.scalar(text("SELECT count(*) FROM incidents WHERE scope IS NULL")) == 1


def test_public_demo_limits(database):
    from apps.api.public import Quotas

    app = create_app(database, public=True)
    first = {"X-TraceRoot-Session": "b" * 64}
    assert call(app, "POST", "/api/demo", headers=first, content=b"x" * 1025).status_code == 413
    quota = Quotas()
    assert all(quota.allow("one", True) for _ in range(30))
    assert not quota.allow("one", True)
    assert quota.allow("two", True)
    assert quota.allow("one", False)
