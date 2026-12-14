"""AI outbox -> HMAC client -> REAL Flask backend (served on a local port) -> REAL PostGIS database."""
import datetime
import socket
import threading
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from werkzeug.serving import make_server

import helpers_ai as h
from database.session import new_session
from integrations import contracts
from models import AiEvent, ProcessingRun
from smartdump_ai.event_intelligence.candidate import EventCandidate
from smartdump_ai.integrations.backend_client import BackendClient, sign
from smartdump_ai.integrations.backend_sink import BackendSink
from smartdump_ai.outbox.sender import OutboxSender
from smartdump_ai.outbox.store import Outbox
from security.hmac_auth import expected_signature

NOW = datetime.datetime(2026, 12, 14, 10, 15, 30, tzinfo=datetime.timezone.utc)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LiveServer:
    def __init__(self, app, port):
        self.app, self.port, self.srv, self.thread = app, port, None, None

    def start(self):
        self.srv = make_server("127.0.0.1", self.port, self.app, threaded=True)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        if self.srv:
            self.srv.shutdown()
            self.thread.join(5)
            self.srv = None


@pytest.fixture()
def env(app, client_for):
    app.config.update(h.APP_CFG)
    admin = client_for("admin@x.org", ["administrator"])
    assert admin.post("/api/v1/monitoring/sources", {"id": h.SRC_ID, "name": "clip.mp4", "source_type": "recorded_video"}).status_code == 201
    port = free_port()
    server = LiveServer(app, port)
    outbox = Outbox(":memory:")
    client = BackendClient(f"http://127.0.0.1:{port}", h.CLIENT_ID, h.SECRET, timeout=2)
    sender = OutboxSender(outbox, client, backoff_fn=lambda attempts: 0)       # no waiting in tests
    record = SimpleNamespace(run_id=str(uuid.uuid4()), source_id=h.SRC_ID, source_type="recorded_video",
                             started_at=NOW.isoformat(), device="cuda:0")
    detector = SimpleNamespace(weights_sha256="e" * 64, weights=SimpleNamespace(stem="yolov8n"))
    sink = BackendSink(outbox)
    yield SimpleNamespace(app=app, server=server, outbox=outbox, sender=sender, sink=sink, record=record,
                          detector=detector, client=client)
    server.stop()


def candidate(**kw):
    return EventCandidate(event_type="suspected_dumping", started_at=NOW, score=0.5,
                          reasoning=[{"rule": "debug_test_event", "detail": "DEBUG ONLY"}], **kw)


def db_count(app, model):
    with app.app_context(), new_session() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_signing_algorithms_agree_between_ai_and_backend():
    args = ("secret", "POST", "/api/v1/ai/events", "1700000000", b'{"a":1}')
    assert sign(*args) == expected_signature(*args)


def test_sink_payload_satisfies_the_v1_contract(env):
    env.sink.run_started(env.record, env.detector)
    env.sink.event(candidate())
    rows = []
    while (row := env.outbox.head()):
        rows.append(row); env.outbox.mark_sent(row.id)
    event = next(r for r in rows if r.kind == "event")
    assert contracts.errors("ai_event", event.body) == []
    assert event.body["source_type"] == "recorded_video"


def test_end_to_end_delivery_creates_run_and_pending_event(env):
    env.server.start()
    env.sink.run_started(env.record, env.detector)
    env.sink.event(candidate())
    assert env.sender.flush_once() == 3                       # model, run, event
    assert env.outbox.counts() == {"pending": 0, "sent": 3, "dead": 0}
    with env.app.app_context(), new_session() as s:
        ev = s.scalar(select(AiEvent))
        assert ev.status == "pending_review" and "DEBUG" in ev.reasoning[0]["detail"]
        assert str(s.scalar(select(ProcessingRun)).id) == env.record.run_id


def test_backend_down_events_queue_then_deliver_after_restart(env):
    env.sink.run_started(env.record, env.detector)
    env.sink.event(candidate())
    assert env.sender.flush_once() == 0                       # backend is NOT running
    assert env.outbox.counts()["pending"] == 3 and env.outbox.counts()["dead"] == 0
    assert db_count(env.app, AiEvent) == 0
    env.server.start()                                        # backend comes back
    assert env.sender.flush_once() == 3
    assert env.outbox.counts()["pending"] == 0 and db_count(env.app, AiEvent) == 1


def test_queue_survives_an_ai_restart(env, tmp_path):
    path = tmp_path / "outbox.sqlite"
    ob = Outbox(path)
    ob.enqueue("event", "/ai/events", {"x": 1}, dedupe_key="k1")
    ob.close()
    assert Outbox(path).counts()["pending"] == 1              # still there after "restart"


def test_local_dedupe_and_backend_idempotency_give_exactly_one_event(env):
    env.server.start()
    env.sink.run_started(env.record, env.detector)
    c = candidate()
    env.sink.event(c); env.sink.event(c)                      # same idempotency key twice
    env.sender.flush_once()
    assert db_count(env.app, AiEvent) == 1
    # a retry after a lost ACK: resend the identical body directly
    env.outbox.enqueue("event", "/ai/events", env.outbox._db.execute("SELECT body FROM outbox WHERE kind='event'").fetchone() and
                       __import__("json").loads(env.outbox._db.execute("SELECT body FROM outbox WHERE kind='event'").fetchone()[0]))
    env.sender.flush_once()
    assert db_count(env.app, AiEvent) == 1


def test_wrong_secret_is_retried_not_discarded_and_never_delivered(env):
    env.server.start()
    env.client.secret = "wrong"
    env.sink.run_started(env.record, env.detector)
    assert env.sender.flush_once() == 0
    assert env.outbox.counts()["dead"] == 0 and env.outbox.counts()["pending"] == 2
    env.client.secret = h.SECRET                              # operator fixes the secret
    assert env.sender.flush_once() == 2


def test_permanently_invalid_message_is_dead_lettered_and_does_not_block_the_queue(env):
    env.server.start()
    env.sink.run_started(env.record, env.detector)
    env.outbox.enqueue("event", "/ai/events", {"schema_version": "1.0"}, dedupe_key="bad")      # violates the contract
    env.sink.event(candidate())
    env.sender.flush_once()
    assert env.outbox.counts() == {"pending": 0, "sent": 3, "dead": 1}
    assert db_count(env.app, AiEvent) == 1


def test_run_waits_for_source_registration_instead_of_being_lost(env, client_for):
    env.server.start()
    env.record.source_id = str(uuid.uuid4())                  # source not registered yet
    env.sink.run_started(env.record, env.detector)
    env.sink.event(candidate())
    env.sender.flush_once()
    assert env.outbox.counts()["dead"] == 0 and env.outbox.counts()["pending"] >= 1
