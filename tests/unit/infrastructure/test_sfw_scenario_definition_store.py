from uuid import UUID, uuid4

import pytest

from rp_engine.core.ports.scenario_definition_store import ScenarioDefinitionStore
from rp_engine.core.scenario.scenario_definition import ScenarioDefinition
from rp_engine.infrastructure.sfw_scenario_definition_store import SfwScenarioDefinitionStore

OWNER = uuid4()


class DictScenarioDefinitionStore(ScenarioDefinitionStore):
    def __init__(self) -> None:
        self.items: dict[str, ScenarioDefinition] = {}
        self.deleted: list[str] = []
        self.restored: list[str] = []

    async def get_by_id(self, scenario_id: str) -> ScenarioDefinition | None:
        return self.items.get(scenario_id)

    async def find_by_owner(self, owner_id: UUID) -> list[ScenarioDefinition]:
        return [s for s in self.items.values() if s.owner_id == owner_id]

    async def list_all(self, *, include_inactive: bool = False) -> list[ScenarioDefinition]:
        return list(self.items.values())

    async def save(self, scenario: ScenarioDefinition) -> None:
        self.items[scenario.id] = scenario

    async def delete(self, scenario_id: str) -> None:
        self.deleted.append(scenario_id)

    async def restore(self, scenario_id: str) -> None:
        self.restored.append(scenario_id)


def _scenario(scenario_id: str, *, nsfw: bool) -> ScenarioDefinition:
    return ScenarioDefinition.create(
        scenario_id=scenario_id,
        owner_id=OWNER,
        name=scenario_id,
        description="",
        metadata={"nsfw": "true"} if nsfw else {},
    )


async def _stores() -> tuple[DictScenarioDefinitionStore, SfwScenarioDefinitionStore]:
    inner = DictScenarioDefinitionStore()
    await inner.save(_scenario("safe", nsfw=False))
    await inner.save(_scenario("adult", nsfw=True))
    return inner, SfwScenarioDefinitionStore(inner)


@pytest.mark.asyncio
async def test_get_by_id_hides_nsfw_scenario() -> None:
    _, store = await _stores()

    assert await store.get_by_id("adult") is None
    safe = await store.get_by_id("safe")
    assert safe is not None and safe.id == "safe"


@pytest.mark.asyncio
async def test_list_all_and_find_by_owner_hide_nsfw_scenarios() -> None:
    _, store = await _stores()

    assert [s.id for s in await store.list_all()] == ["safe"]
    assert [s.id for s in await store.find_by_owner(OWNER)] == ["safe"]


@pytest.mark.asyncio
async def test_writes_pass_through_so_the_database_stays_complete() -> None:
    inner, store = await _stores()

    await store.save(_scenario("adult-2", nsfw=True))
    await store.delete("adult")
    await store.restore("adult")

    assert "adult-2" in inner.items
    assert inner.deleted == ["adult"]
    assert inner.restored == ["adult"]
