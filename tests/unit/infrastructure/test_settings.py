import pytest
from pydantic import ValidationError

from rp_engine.app.main import build_container
from rp_engine.infrastructure.config.settings import Settings
from rp_engine.infrastructure.postgres import (
    PostgresConversationStore,
)
from rp_engine.infrastructure.postgres.repositories import (
    PostgresScenarioDefinitionStore,
    PostgresScenarioSessionStore,
)
from rp_engine.infrastructure.sfw_scenario_definition_store import SfwScenarioDefinitionStore
from rp_engine.infrastructure.sfw_scenario_session_store import SfwScenarioSessionStore


def test_missing_telegram_token_raises_clear_error() -> None:
    settings = Settings(telegram_enabled=True, telegram_bot_token="")

    with pytest.raises(ValueError, match="RP_ENGINE_TELEGRAM_BOT_TOKEN must be set"):
        build_container(settings)


def test_telegram_admin_user_id_is_stripped() -> None:
    settings = Settings(telegram_admin_user_id=" 12345 ")

    assert settings.telegram_admin_user_id == "12345"


def test_missing_lmstudio_host_fails_validation() -> None:
    with pytest.raises(ValidationError, match="RP_ENGINE_LMSTUDIO_API_HOST must not be empty"):
        Settings(lmstudio_api_host="")


def test_invalid_lmstudio_host_format_fails_validation() -> None:
    with pytest.raises(ValidationError, match="host:port format"):
        Settings(lmstudio_api_host="localhost")


def test_missing_lmstudio_model_fails_validation() -> None:
    with pytest.raises(ValidationError, match="RP_ENGINE_LMSTUDIO_MODEL must not be empty"):
        Settings(lmstudio_model="   ")


def test_invalid_port_fails_validation() -> None:
    with pytest.raises(ValidationError):
        Settings(app_port=70000)


def test_development_mode_allows_running_without_telegram() -> None:
    settings = Settings(app_environment="development", telegram_enabled=False)

    container = build_container(settings)

    assert container.telegram_runtime is None


def test_empty_telegram_unauthorized_message_fails_validation() -> None:
    with pytest.raises(ValidationError, match="RP_ENGINE_TELEGRAM_UNAUTHORIZED_MESSAGE"):
        Settings(telegram_unauthorized_message="   ")


def test_lmstudio_max_tokens_rejects_negative_values() -> None:
    with pytest.raises(ValidationError):
        Settings(lmstudio_max_tokens=-1)


def test_lmstudio_max_tokens_zero_means_unlimited() -> None:
    assert Settings(lmstudio_max_tokens=0).lmstudio_max_tokens == 0


def test_lmstudio_max_tokens_empty_string_means_unlimited() -> None:
    assert Settings(lmstudio_max_tokens="").lmstudio_max_tokens == 0  # type: ignore[arg-type]


def test_lmstudio_temperature_rejects_negative_values() -> None:
    with pytest.raises(ValidationError):
        Settings(lmstudio_temperature=-0.1)


def test_telegram_message_max_length_rejects_non_positive_values() -> None:
    with pytest.raises(ValidationError):
        Settings(telegram_message_max_length=0)


def test_invalid_debug_generation_trace_mode_fails_validation() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"debug_generation_trace": "verbose"})


def test_default_unauthorized_message_mentions_beta_request() -> None:
    settings = Settings()

    assert "closed beta" in settings.telegram_unauthorized_message
    assert "/beta" in settings.telegram_unauthorized_message


def test_build_container_uses_postgres_stores() -> None:
    settings = Settings(telegram_enabled=False, sfw_mode=False)

    container = build_container(settings)

    assert isinstance(container.chat_service._conversation_store, PostgresConversationStore)
    assert isinstance(container.chat_service._scenario_session_store, PostgresScenarioSessionStore)
    assert isinstance(
        container.chat_service._scenario_definition_store, PostgresScenarioDefinitionStore
    )


def test_empty_postgres_host_fails_validation() -> None:
    with pytest.raises(ValidationError, match="RP_ENGINE_POSTGRES_HOST must not be empty"):
        Settings(postgres_host="   ")


def test_scenario_catalog_dirs_defaults_to_data_catalog() -> None:
    # _env_file=None isolates this from the developer's local .env, which may set
    # RP_ENGINE_SCENARIO_CATALOG_DIRS for real use.
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.scenario_catalog_dirs == ["data/catalog"]


def test_scenario_catalog_dirs_parses_comma_delimited_string() -> None:
    settings = Settings(scenario_catalog_dirs="data/catalog, data/catalog-local")  # type: ignore[arg-type]

    assert settings.scenario_catalog_dirs == ["data/catalog", "data/catalog-local"]


def test_scenario_catalog_dirs_accepts_a_list() -> None:
    settings = Settings(scenario_catalog_dirs=["data/catalog", "data/catalog-local"])

    assert settings.scenario_catalog_dirs == ["data/catalog", "data/catalog-local"]


def test_scenario_catalog_dirs_rejects_empty_value() -> None:
    with pytest.raises(ValidationError, match="RP_ENGINE_SCENARIO_CATALOG_DIRS must not be empty"):
        Settings(scenario_catalog_dirs="")  # type: ignore[arg-type]


def test_sfw_mode_is_off_by_default() -> None:
    assert Settings.model_fields["sfw_mode"].default is False


def test_without_sfw_mode_the_normal_model_is_used() -> None:
    settings = Settings(lmstudio_model="normal-model", sfw_mode=False)

    assert settings.active_lmstudio_model == "normal-model"


def test_sfw_mode_switches_to_the_sfw_model() -> None:
    settings = Settings(
        lmstudio_model="normal-model",
        sfw_mode=True,
        sfw_lmstudio_model="safe-model",
    )

    assert settings.active_lmstudio_model == "safe-model"


def test_sfw_mode_default_model_is_censored_gemma() -> None:
    assert Settings.model_fields["sfw_lmstudio_model"].default == "google/gemma-4-12b"


def test_missing_sfw_lmstudio_model_fails_validation() -> None:
    with pytest.raises(ValidationError, match="RP_ENGINE_SFW_LMSTUDIO_MODEL must not be empty"):
        Settings(sfw_lmstudio_model="  ")


def test_build_container_in_sfw_mode_hides_nsfw_scenarios_and_asks_for_sfw_text() -> None:
    settings = Settings(telegram_enabled=False, sfw_mode=True)

    container = build_container(settings)

    assert isinstance(container.chat_service._scenario_definition_store, SfwScenarioDefinitionStore)
    assert isinstance(
        container.playthrough_service._scenario_definition_store, SfwScenarioDefinitionStore
    )
    assert container.chat_service._conversation_builder._sfw_mode is True
    assert isinstance(container.chat_service._scenario_session_store, SfwScenarioSessionStore)
