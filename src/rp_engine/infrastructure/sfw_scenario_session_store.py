from collections.abc import Iterable
from uuid import UUID

from rp_engine.core.ports.scenario_definition_store import ScenarioDefinitionStore
from rp_engine.core.ports.scenario_session_store import ScenarioSessionStore
from rp_engine.core.scenario.scenario_session import ScenarioSession, SessionOwnerKind


class SfwScenarioSessionStore(ScenarioSessionStore):
    """Wraps a session store and hides the sessions of NSFW scenarios. SFW mode only.

    Every read acts as if such a session does not exist, so its transcript, traces, memory
    and export are hidden too: each of those reads looks the session up first. Writes pass
    through unchanged, so nothing is lost when SFW mode is turned off.

    `scenarios` must be the unfiltered definition store. The SFW one answers None for an
    NSFW scenario and for a missing one alike, and only the first must hide a session.
    """

    def __init__(self, inner: ScenarioSessionStore, scenarios: ScenarioDefinitionStore) -> None:
        self._inner = inner
        self._scenarios = scenarios

    async def _nsfw_ids(self, scenario_ids: Iterable[str]) -> set[str]:
        nsfw: set[str] = set()
        for scenario_id in set(scenario_ids):
            scenario = await self._scenarios.get_by_id(scenario_id)
            if scenario is not None and scenario.is_nsfw:
                nsfw.add(scenario_id)
        return nsfw

    async def _visible(self, session: ScenarioSession | None) -> ScenarioSession | None:
        if session is None or await self._nsfw_ids([session.scenario_definition_id]):
            return None
        return session

    async def get_by_id(self, session_id: UUID) -> ScenarioSession | None:
        return await self._visible(await self._inner.get_by_id(session_id))

    async def find_by_owner(
        self,
        owner_kind: str,
        owner_id: UUID,
        *,
        include_deleted: bool = False,
    ) -> list[ScenarioSession]:
        sessions = await self._inner.find_by_owner(
            owner_kind, owner_id, include_deleted=include_deleted
        )
        nsfw = await self._nsfw_ids(s.scenario_definition_id for s in sessions)
        return [s for s in sessions if s.scenario_definition_id not in nsfw]

    async def find_by_definition(
        self,
        *,
        owner_kind: SessionOwnerKind,
        owner_id: UUID,
        scenario_definition_id: str,
    ) -> ScenarioSession | None:
        return await self._visible(
            await self._inner.find_by_definition(
                owner_kind=owner_kind,
                owner_id=owner_id,
                scenario_definition_id=scenario_definition_id,
            )
        )

    async def count_live_by_definition(self) -> dict[str, int]:
        counts = await self._inner.count_live_by_definition()
        hidden = await self._nsfw_ids(counts)
        return {k: v for k, v in counts.items() if k not in hidden}

    async def save(self, session: ScenarioSession) -> ScenarioSession:
        return await self._inner.save(session)

    async def delete(self, session_id: UUID) -> None:
        await self._inner.delete(session_id)

    async def set_active_for_owner(
        self,
        *,
        owner_kind: SessionOwnerKind,
        owner_id: UUID,
        session_id: UUID,
    ) -> None:
        await self._inner.set_active_for_owner(
            owner_kind=owner_kind, owner_id=owner_id, session_id=session_id
        )

    async def get_active_for_owner(
        self,
        *,
        owner_kind: SessionOwnerKind,
        owner_id: UUID,
    ) -> ScenarioSession | None:
        return await self._visible(
            await self._inner.get_active_for_owner(owner_kind=owner_kind, owner_id=owner_id)
        )
