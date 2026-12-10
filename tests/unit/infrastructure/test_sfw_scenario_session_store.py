from uuid import UUID, uuid4

import pytest

from rp_engine.core.ports.scenario_session_store import ScenarioSessionStore
from rp_engine.core.scenario.scenario_session import ScenarioSession, SessionOwnerKind
from rp_engine.infrastructure.sfw_scenario_session_store import SfwScenarioSessionStore
from tests.unit.infrastructure.test_sfw_scenario_definition_store import (
    DictScenarioDefinitionStore,
    _scenario,
)

OWNER = uuid4()


class DictScenarioSessionStore(ScenarioSessionStore):
    def __init__(self) -> None:
        self.items: dict[UUID, ScenarioSession] = {}
        self.active: UUID | None = None
        self.deleted: list[UUID] = []

    async def get_by_id(self, session_id: UUID) -> ScenarioSession | None:
        return self.items.get(session_id)

    async def find_by_owner(
        self, owner_kind: str, owner_id: UUID, *, include_deleted: bool = False
    ) -> list[ScenarioSession]:
        return [s for s in self.items.values() if s.owner_id == owner_id]

    async def find_by_definition(
        self, *, owner_kind: SessionOwnerKind, owner_id: UUID, scenario_definition_id: str
    ) -> ScenarioSession | None:
        for session in self.items.values():
            if session.scenario_definition_id == scenario_definition_id:
                return session
        return None

    async def count_live_by_definition(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for session in self.items.values():
            key = session.scenario_definition_id
            counts[key] = counts.get(key, 0) + 1
        return counts

    async def save(self, session: ScenarioSession) -> ScenarioSession:
        self.items[session.id] = session
        return session

    async def delete(self, session_id: UUID) -> None:
        self.deleted.append(session_id)

    async def set_active_for_owner(
        self, *, owner_kind: SessionOwnerKind, owner_id: UUID, session_id: UUID
    ) -> None:
        self.active = session_id

    async def get_active_for_owner(
        self, *, owner_kind: SessionOwnerKind, owner_id: UUID
    ) -> ScenarioSession | None:
        return self.items.get(self.active) if self.active is not None else None


def _session(scenario_id: str) -> ScenarioSession:
    return ScenarioSession(
        id=uuid4(), scenario_definition_id=scenario_id, owner_kind="user", owner_id=OWNER
    )


async def _stores() -> tuple[
    DictScenarioSessionStore, SfwScenarioSessionStore, ScenarioSession, ScenarioSession
]:
    scenarios = DictScenarioDefinitionStore()
    await scenarios.save(_scenario("safe", nsfw=False))
    await scenarios.save(_scenario("adult", nsfw=True))
    inner = DictScenarioSessionStore()
    safe = await inner.save(_session("safe"))
    adult = await inner.save(_session("adult"))
    return inner, SfwScenarioSessionStore(inner, scenarios), safe, adult


@pytest.mark.asyncio
async def test_get_by_id_hides_a_session_of_an_nsfw_scenario() -> None:
    _, store, safe, adult = await _stores()

    assert await store.get_by_id(adult.id) is None
    assert await store.get_by_id(safe.id) == safe


@pytest.mark.asyncio
async def test_a_session_whose_scenario_is_missing_stays_visible() -> None:
    inner, store, _, _ = await _stores()
    orphan = await inner.save(_session("gone"))

    assert await store.get_by_id(orphan.id) == orphan


@pytest.mark.asyncio
async def test_owner_list_definition_lookup_and_counts_hide_nsfw_sessions() -> None:
    _, store, safe, _ = await _stores()

    assert await store.find_by_owner("user", OWNER) == [safe]
    assert (
        await store.find_by_definition(
            owner_kind="user", owner_id=OWNER, scenario_definition_id="adult"
        )
        is None
    )
    assert await store.count_live_by_definition() == {"safe": 1}


@pytest.mark.asyncio
async def test_active_session_of_an_nsfw_scenario_is_hidden() -> None:
    _, store, _, adult = await _stores()
    await store.set_active_for_owner(owner_kind="user", owner_id=OWNER, session_id=adult.id)

    assert await store.get_active_for_owner(owner_kind="user", owner_id=OWNER) is None


@pytest.mark.asyncio
async def test_writes_pass_through_so_nothing_is_lost() -> None:
    inner, store, _, adult = await _stores()

    await store.delete(adult.id)
    await store.set_active_for_owner(owner_kind="user", owner_id=OWNER, session_id=adult.id)

    assert inner.deleted == [adult.id]
    assert inner.active == adult.id
