from uuid import UUID

from rp_engine.core.ports.scenario_definition_store import ScenarioDefinitionStore
from rp_engine.core.scenario.scenario_definition import ScenarioDefinition


class SfwScenarioDefinitionStore(ScenarioDefinitionStore):
    """Wraps a scenario store and hides NSFW scenarios. Used only in SFW mode.

    Every read acts as if an NSFW scenario does not exist. Because every caller (Telegram,
    the admin panel, the chat turn) reads through the store, one wrapper hides the
    scenarios everywhere. Writes pass through unchanged, so the boot catalog import keeps
    the database complete and turning SFW mode off brings everything back.
    """

    def __init__(self, inner: ScenarioDefinitionStore) -> None:
        self._inner = inner

    async def get_by_id(self, scenario_id: str) -> ScenarioDefinition | None:
        scenario = await self._inner.get_by_id(scenario_id)
        if scenario is None or scenario.is_nsfw:
            return None
        return scenario

    async def find_by_owner(self, owner_id: UUID) -> list[ScenarioDefinition]:
        return [s for s in await self._inner.find_by_owner(owner_id) if not s.is_nsfw]

    async def list_all(self, *, include_inactive: bool = False) -> list[ScenarioDefinition]:
        scenarios = await self._inner.list_all(include_inactive=include_inactive)
        return [s for s in scenarios if not s.is_nsfw]

    async def save(self, scenario: ScenarioDefinition) -> None:
        await self._inner.save(scenario)

    async def delete(self, scenario_id: str) -> None:
        await self._inner.delete(scenario_id)

    async def restore(self, scenario_id: str) -> None:
        await self._inner.restore(scenario_id)
