from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from signalops.domain.ai import AIGenerationKind, AIGenerationStatus
from signalops.domain.outbox import OutboxEventType, OutboxStatus
from signalops.domain.semantic import SemanticDocument, SemanticEntityType, SemanticIndexStatus
from signalops.infrastructure.database.models import (
    AICitationModel,
    AIGenerationModel,
    IncidentModel,
    OrganizationModel,
    OutboxEventModel,
    SemanticIndexRecordModel,
    UserModel,
)
from signalops.infrastructure.repositories.outbox import SqlAlchemyOutboxRepository, enqueue_outbox
from signalops.infrastructure.settings import Settings
from signalops.interfaces import worker as worker_module
from signalops.interfaces.api import main as api_main
from signalops.interfaces.deploy_check import _has_active_generation_guard


def worker_settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "in_process_worker_enabled": False,
        "in_process_worker_poll_interval_seconds": 0.5,
        "in_process_worker_batch_size": 5,
        "in_process_worker_shutdown_timeout_seconds": 1.0,
    }
    values.update(changes)
    return Settings(**values)  # type: ignore[arg-type]


async def test_lifespan_disabled_worker_spawns_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        api_main, "get_settings", lambda: worker_settings(in_process_worker_enabled=False)
    )
    monkeypatch.setattr(api_main, "close_dependencies", AsyncMock())
    monkeypatch.setattr(api_main, "close_database", AsyncMock())

    async with api_main.lifespan(api_main.app):
        assert api_main.app.state.in_process_worker_task is None


async def test_lifespan_worker_non_blocking_startup_and_graceful_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = asyncio.Event()
    stopped = asyncio.Event()
    call_order: list[str] = []

    class FakeRuntime:
        def __init__(self, _settings: Settings, **_kwargs: object) -> None:
            self._stop = asyncio.Event()
            assert _kwargs.get("close_db_on_exit") is False

        async def run(self) -> None:
            call_order.append("worker_run")
            started.set()
            await self._stop.wait()
            stopped.set()
            call_order.append("worker_exit")

        def stop(self) -> None:
            call_order.append("worker_stop")
            self._stop.set()

    async def fake_close_deps() -> None:
        call_order.append("close_deps")

    async def fake_close_db() -> None:
        call_order.append("close_db")

    monkeypatch.setattr(
        api_main, "get_settings", lambda: worker_settings(in_process_worker_enabled=True)
    )
    monkeypatch.setattr(api_main, "WorkerRuntime", FakeRuntime)
    monkeypatch.setattr(api_main, "close_dependencies", fake_close_deps)
    monkeypatch.setattr(api_main, "close_database", fake_close_db)

    async with api_main.lifespan(api_main.app):
        task = api_main.app.state.in_process_worker_task
        assert task is not None and not task.done()
        await asyncio.wait_for(started.wait(), timeout=1.0)
        # API liveness remains immediately responsive while worker loop runs
        async with AsyncClient(
            transport=ASGITransport(app=api_main.app), base_url="http://test"
        ) as test_client:
            live = await test_client.get("/api/v1/health/live")
            assert live.status_code == 200

    assert stopped.is_set()
    assert api_main.app.state.in_process_worker_task is None
    assert call_order == ["worker_run", "worker_stop", "worker_exit", "close_deps", "close_db"]


async def test_lifespan_worker_bounded_cancellation_on_hung_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cancelled = asyncio.Event()

    class HangingRuntime:
        def __init__(self, _settings: Settings, **_kwargs: object) -> None:
            pass

        async def run(self) -> None:
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                cancelled.set()
                raise

        def stop(self) -> None:
            pass

    monkeypatch.setattr(
        api_main,
        "get_settings",
        lambda: worker_settings(
            in_process_worker_enabled=True,
            in_process_worker_shutdown_timeout_seconds=1.0,
        ),
    )
    monkeypatch.setattr(api_main, "WorkerRuntime", HangingRuntime)
    monkeypatch.setattr(api_main, "close_dependencies", AsyncMock())
    monkeypatch.setattr(api_main, "close_database", AsyncMock())

    async with api_main.lifespan(api_main.app):
        await asyncio.sleep(0)

    assert cancelled.is_set()
    assert api_main.app.state.in_process_worker_task is None


async def test_lifespan_records_unexpected_worker_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    failed = asyncio.Event()

    class CrashingRuntime:
        def __init__(self, _settings: Settings, **_kwargs: object) -> None:
            pass

        async def run(self) -> None:
            try:
                raise RuntimeError("unexpected supervisor boom")
            finally:
                failed.set()

        def stop(self) -> None:
            pass

    monkeypatch.setattr(
        api_main, "get_settings", lambda: worker_settings(in_process_worker_enabled=True)
    )
    monkeypatch.setattr(api_main, "WorkerRuntime", CrashingRuntime)
    monkeypatch.setattr(api_main, "close_dependencies", AsyncMock())
    monkeypatch.setattr(api_main, "close_database", AsyncMock())

    async with api_main.lifespan(api_main.app):
        await asyncio.wait_for(failed.wait(), timeout=1.0)
        await asyncio.sleep(0)
        assert api_main.app.state.in_process_worker_error == "RuntimeError"


async def test_worker_runtime_lazy_idle_poll_and_error_backoff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created_providers = 0

    def counting_embeddings(*_args: object, **_kwargs: object) -> object:
        nonlocal created_providers
        created_providers += 1
        raise AssertionError("Idle poll should not instantiate embedding provider clients")

    class EmptyOutboxRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def claim_events(self, **_kwargs: object) -> list[object]:
            return []

    class DummySessionCtx:
        async def __aenter__(self) -> object:
            return object()

        async def __aexit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(worker_module, "create_embedding_provider", counting_embeddings)
    monkeypatch.setattr(worker_module, "SqlAlchemyOutboxRepository", EmptyOutboxRepo)
    monkeypatch.setattr(worker_module, "session_factory", lambda: DummySessionCtx())

    runtime = worker_module.WorkerRuntime(
        worker_settings(), poll_interval_seconds=0.5, batch_size=5, close_db_on_exit=False
    )
    assert await runtime._poll_once() == 0
    assert created_providers == 0

    # Verify consecutive poll errors back off smoothly and stop exits cleanly
    poll_calls = 0
    wait_timeouts: list[float] = []

    async def failing_poll() -> int:
        nonlocal poll_calls
        poll_calls += 1
        runtime._last_poll_failed = True
        if poll_calls >= 3:
            runtime.stop()
        return 0

    async def fake_wait(delay_seconds: float) -> None:
        wait_timeouts.append(delay_seconds)

    runtime._poll_once = failing_poll  # type: ignore[method-assign]
    runtime._wait_stop = fake_wait  # type: ignore[method-assign]
    close_db_mock = AsyncMock()
    monkeypatch.setattr(worker_module, "close_database", close_db_mock)
    await runtime.run()
    assert wait_timeouts == [0.5, 1.0, 2.0]
    close_db_mock.assert_not_awaited()


async def test_postgres_worker_end_to_end_indexing_briefing_dead_letter_and_leases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_settings = Settings(_env_file=None)
    engine = create_async_engine(base_settings.database_url)
    test_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception as exc:
            pytest.skip(f"PostgreSQL unavailable for worker integration test: {type(exc).__name__}")

        org_id, user_id, incident_id, dead_event_id = uuid4(), uuid4(), uuid4(), uuid4()
        generation_id = uuid4()
        upserts: list[tuple[str, str, int]] = []
        search_ids: list[str] = []

        class StubVectorStore:
            def __init__(self, *_args: object, **_kwargs: object) -> None:
                pass

            async def replace_entity(
                self,
                doc: SemanticDocument,
                chunks: list[str],
                vectors: list[list[float]],
                version: str,
            ) -> None:
                del vectors, version
                upserts.append((str(doc.entity_type), str(doc.entity_id), len(chunks)))

            async def search(self, *_args: object, **_kwargs: object) -> list[object]:
                search_ids.append("searched")
                return []

            async def aclose(self) -> None:
                return None

        class BudgetFakeRedis:
            def __init__(self) -> None:
                self.counts: dict[str, int] = {}

            async def eval(self, _script: str, _numkeys: int, *args: object) -> list[int]:
                rpd_key, rpm_key, tpm_key = str(args[0]), str(args[1]), str(args[2])
                reqs, tokens = int(str(args[6])), int(str(args[7]))
                self.counts[rpd_key] = self.counts.get(rpd_key, 0) + reqs
                self.counts[rpm_key] = self.counts.get(rpm_key, 0) + reqs
                self.counts[tpm_key] = self.counts.get(tpm_key, 0) + tokens
                return [1, 0]

        def groq_transport(request: httpx.Request) -> httpx.Response:
            assert request.url == httpx.URL("https://api.groq.com/openai/v1/chat/completions")
            payload = {
                "executiveSummary": "Worker generated executive summary.",
                "technicalSummary": "Worker generated technical summary.",
                "currentStatus": "Investigating checkout latency spike.",
                "likelyContributingFactors": ["Upstream dependency timeout"],
                "timelineHighlights": ["Incident detected"],
                "evidenceSummary": ["No attached evidence items yet"],
                "relevantRunbooks": [],
                "relatedIncidents": [],
                "openQuestions": ["What triggered upstream latency?"],
                "suggestedNextSteps": ["Inspect service telemetry before mitigating."],
                "citedSourceIds": [str(incident_id)],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"finish_reason": "stop", "message": {"content": json.dumps(payload)}}
                    ],
                    "usage": {"prompt_tokens": 300, "completion_tokens": 180},
                },
            )

        fake_redis = BudgetFakeRedis()
        test_settings = Settings(
            _env_file=None,
            database_url=base_settings.database_url,
            embedding_provider="deterministic",
            embedding_dimensions=256,
            embedding_version="deterministic-v1",
            ai_provider="openai",
            ai_openai_api_key="gsk_worker_integration_secret",
            ai_openai_model="openai/gpt-oss-20b",
            ai_openai_base_url="https://api.groq.com/openai/v1",
            in_process_worker_enabled=True,
            in_process_worker_batch_size=5,
        )

        # Patch WorkerRuntime dependencies to use isolated deterministic fakes + test session_maker
        from signalops.infrastructure.ai_providers import OpenAICompatibleProvider
        from signalops.infrastructure.rate_limits import RedisAIBudgetGuard

        def fake_create_ai(cfg: Settings, **kw: object) -> OpenAICompatibleProvider:
            return OpenAICompatibleProvider(
                cfg,
                transport=httpx.MockTransport(groq_transport),
                budget_guard=RedisAIBudgetGuard(
                    kw["redis"],  # type: ignore[arg-type]
                    provider="openai",
                    rpm_limit=cfg.ai_openai_rpm_limit,
                    tpm_limit=cfg.ai_openai_tpm_limit,
                    rpd_limit=cfg.ai_openai_rpd_limit,
                ),
                max_retries=0,
            )

        monkeypatch.setattr(worker_module, "session_factory", test_session_maker)
        monkeypatch.setattr(worker_module, "QdrantVectorStore", StubVectorStore)
        monkeypatch.setattr(worker_module, "create_ai_provider", fake_create_ai)

        try:
            async with test_session_maker() as setup_session:
                now = datetime.now(UTC)
                setup_session.add(
                    OrganizationModel(
                        id=org_id, slug=f"worker-pg-{org_id.hex[:8]}", name="Worker Test Org"
                    )
                )
                setup_session.add(
                    UserModel(
                        id=user_id,
                        email=f"worker-{user_id.hex[:8]}@example.com",
                        display_name="Worker Tester",
                        password_hash="not-used",
                        is_active=True,
                    )
                )
                await setup_session.flush()
                setup_session.add(
                    IncidentModel(
                        id=incident_id,
                        organization_id=org_id,
                        number=9902,
                        title="Checkout worker integration incident",
                        severity="sev2",
                        status="investigating",
                        started_at=now,
                        detected_at=now,
                        created_by_user_id=user_id,
                    )
                )
                await setup_session.flush()
                setup_session.add(
                    AIGenerationModel(
                        id=generation_id,
                        organization_id=org_id,
                        incident_id=incident_id,
                        requested_by_user_id=user_id,
                        kind=AIGenerationKind.INCIDENT_BRIEFING.value,
                        status=AIGenerationStatus.QUEUED.value,
                        prompt_version="incident-briefing-v1",
                        provider="openai",
                        model="openai/gpt-oss-20b",
                        warnings=[],
                    )
                )
                setup_session.add(
                    OutboxEventModel(
                        id=dead_event_id,
                        organization_id=org_id,
                        aggregate_type="incident",
                        aggregate_id=incident_id,
                        event_type=OutboxEventType.INCIDENT_CREATED.value,
                        payload={"historical": True},
                        status=OutboxStatus.DEAD_LETTER.value,
                        available_at=now - timedelta(days=30),
                        attempts=5,
                        max_attempts=5,
                        last_error="Historical failure preserved",
                    )
                )
                enqueue_outbox(
                    setup_session,
                    organization_id=org_id,
                    aggregate_type="incident",
                    aggregate_id=incident_id,
                    event_type=OutboxEventType.INCIDENT_CREATED.value,
                    payload={"source": "worker_test"},
                )
                enqueue_outbox(
                    setup_session,
                    organization_id=org_id,
                    aggregate_type="ai_generation",
                    aggregate_id=generation_id,
                    event_type=OutboxEventType.AI_BRIEFING_REQUESTED.value,
                    payload={"incidentId": str(incident_id)},
                )
                await setup_session.commit()

            runtime = worker_module.WorkerRuntime(
                test_settings,
                redis=fake_redis,  # type: ignore[arg-type]
                batch_size=5,
                close_db_on_exit=False,
            )
            processed = await runtime._poll_once()
            assert processed == 2
            assert len(upserts) == 1 and upserts[0][1] == str(incident_id)
            assert len(search_ids) == 1
            assert [v for k, v in fake_redis.counts.items() if ":rpd:" in k] == [1]

            async with test_session_maker() as verify_session:
                gen = await verify_session.scalar(
                    select(AIGenerationModel).where(AIGenerationModel.id == generation_id)
                )
                assert gen is not None and gen.status == AIGenerationStatus.COMPLETED.value
                assert gen.input_token_count == 300 and gen.output_token_count == 180
                citation_count = await verify_session.scalar(
                    select(func.count())
                    .select_from(AICitationModel)
                    .where(AICitationModel.generation_id == generation_id)
                )
                assert citation_count == 1

                index_record = await verify_session.scalar(
                    select(SemanticIndexRecordModel).where(
                        SemanticIndexRecordModel.organization_id == org_id,
                        SemanticIndexRecordModel.entity_type == SemanticEntityType.INCIDENT.value,
                        SemanticIndexRecordModel.entity_id == incident_id,
                    )
                )
                assert index_record is not None
                assert index_record.status == SemanticIndexStatus.INDEXED.value

                dead_row = await verify_session.scalar(
                    select(OutboxEventModel).where(OutboxEventModel.id == dead_event_id)
                )
                assert dead_row is not None
                assert dead_row.status == OutboxStatus.DEAD_LETTER.value
                assert dead_row.attempts == 5

                # Test SQLAlchemy fenced renew_leases + release_events atomicity cleanly
                extra_event = enqueue_outbox(
                    verify_session,
                    organization_id=org_id,
                    aggregate_type="incident",
                    aggregate_id=incident_id,
                    event_type=OutboxEventType.INCIDENT_UPDATED.value,
                    payload={"source": "lease_test"},
                )
                await verify_session.commit()
                outbox_repo = SqlAlchemyOutboxRepository(verify_session)
                t0 = datetime.now(UTC)
                claimed = await outbox_repo.claim_events(
                    batch_size=5, now=t0, lease_timeout=timedelta(seconds=60)
                )
                assert [e.id for e in claimed] == [extra_event.id]
                assert claimed[0].attempts == 1
                renewed = await outbox_repo.renew_leases(claimed, t0 + timedelta(seconds=10))
                assert len(renewed) == 1
                assert await outbox_repo.release_events(renewed, t0 + timedelta(seconds=12)) == 1
                released = await outbox_repo.get_event(org_id, extra_event.id)
                assert released is not None
                assert released.status == OutboxStatus.PENDING
                assert released.attempts == 0
                assert released.claimed_at is None

                # Two-session Postgres check: stale worker cannot interfere with reclaimed worker
                async with test_session_maker() as session_a, test_session_maker() as session_b:
                    repo_a = SqlAlchemyOutboxRepository(session_a)
                    repo_b = SqlAlchemyOutboxRepository(session_b)
                    stale_claimed = await repo_a.claim_events(
                        batch_size=5,
                        now=t0 + timedelta(seconds=20),
                        lease_timeout=timedelta(seconds=60),
                    )
                    assert [e.id for e in stale_claimed] == [extra_event.id]
                    stale_ev = stale_claimed[0]
                    assert stale_ev.attempts == 1

                    # Lease expires; Worker B reclaims cleanly
                    reclaimed = await repo_b.claim_events(
                        batch_size=5,
                        now=t0 + timedelta(seconds=120),
                        lease_timeout=timedelta(seconds=60),
                    )
                    assert [e.id for e in reclaimed] == [extra_event.id]
                    active_ev = reclaimed[0]
                    assert active_ev.attempts == 2

                    # Stale Worker A attempts to renew, release, complete, and fail are all rejected
                    assert await repo_a.renew_leases([stale_ev], t0 + timedelta(seconds=130)) == []
                    assert await repo_a.release_events([stale_ev], t0 + timedelta(seconds=130)) == 0
                    assert (
                        await repo_a.mark_completed(
                            stale_ev.id,
                            t0 + timedelta(seconds=130),
                            claimed_at=stale_ev.claimed_at,
                            attempts=stale_ev.attempts,
                        )
                        is False
                    )
                    assert (
                        await repo_a.mark_failed(
                            stale_ev,
                            "stale worker failure",
                            t0 + timedelta(seconds=140),
                            t0 + timedelta(seconds=130),
                        )
                        is None
                    )

                    # Active Worker B still owns the event and completes cleanly
                    assert (
                        await repo_b.mark_completed(
                            active_ev.id,
                            t0 + timedelta(seconds=135),
                            claimed_at=active_ev.claimed_at,
                            attempts=active_ev.attempts,
                        )
                        is True
                    )
                    finished = await repo_b.get_event(org_id, extra_event.id)
                    assert finished is not None and finished.status == OutboxStatus.COMPLETED

                # Verify deploy_check active-generation catalog check passes against 0010 DB
                assert await _has_active_generation_guard(base_settings.database_url) is True
        finally:
            async with test_session_maker() as cleanup_session:
                org = await cleanup_session.scalar(
                    select(OrganizationModel).where(OrganizationModel.id == org_id)
                )
                if org is not None:
                    await cleanup_session.delete(org)
                user = await cleanup_session.scalar(
                    select(UserModel).where(UserModel.id == user_id)
                )
                if user is not None:
                    await cleanup_session.delete(user)
                await cleanup_session.commit()
    finally:
        await engine.dispose()
