"""Application configuration sourced from the environment and dotenv files."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "dev", "stage", "prod"]
LogFormat = Literal["json", "console"]

_VALID_LOG_LEVELS = frozenset({"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"})


class Settings(BaseSettings):
    """Strongly-typed application settings.

    Values are read (in order of precedence) from ``APP_``-prefixed environment variables, then the
    ``.env`` and ``secrets.env`` dotenv files, and finally the defaults declared here.
    Required settings without a default cause a validation error at startup. Optional credentials
    are validated lazily (see :func:`yagsvc.errors.require_setting`) by the features that use them.
    """

    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=(".env", "secrets.env"),
        env_file_encoding="utf-8",
        # empty values (e.g. placeholders in secrets.env) count as unset
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    # service
    environment: Environment = "local"
    service_name: str = "yagsvc"
    debug: bool = False
    log_level: str = "INFO"
    # defaults to colored human-readable "console" lines locally and to "json" elsewhere
    log_format: LogFormat = Field(default=None, validate_default=True)
    host: str = "0.0.0.0"  # noqa: S104 - the service is designed to run in a container
    port: int = Field(default=8080, ge=1, le=65535)
    workers: int = Field(default=1, ge=1)
    graceful_shutdown_timeout_seconds: int = Field(default=30, ge=0)

    # sqldb: a single database user for all schemas
    db_host: str
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_user: str = "yag"
    db_password: SecretStr
    db_name: str = "yag"
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)
    db_pool_timeout_seconds: float = Field(default=30.0, gt=0)
    db_pool_recycle_seconds: int = Field(default=1800, gt=0)
    db_command_timeout_seconds: float = Field(default=30.0, gt=0)
    # Extra keyword arguments for sqlalchemy.create_engine, supplied as a JSON object.
    # Keys override the engine arguments derived from the db_* settings above.
    sqldb_engine_options: dict[str, Any] = Field(default_factory=dict)

    # port: app releases publishing
    ports_data_media_dir: Path = Path("/mnt/data/media")
    ports_cdn_bucket: str = "cdn.yag.im"
    ports_aws_profile: str | None = "yag-prod"
    igdb_client_id: str | None = None
    igdb_client_secret: SecretStr | None = None

    # app: apps search and run
    # data centers should go from West to East for the smart RTT configuration
    data_centers: list[str]
    runners_conf: dict[str, dict[str, Any]]

    # jukebox: cluster nodes and containers
    fps: int = 60
    signaler_host: str
    signaler_uri: str
    stun_uri: str
    jukebox_container_app_dir: str = "/opt/yag"
    jukebox_container_env_gst_debug: str | None = None
    jukebox_container_streamd_loading_duration: int = 5
    jukebox_container_streamd_max_inactivity_duration: int = 600
    jukebox_container_user: str = "gamer"
    jukebox_docker_repo_prefix: str
    docker_api_port: int = Field(default=2375, ge=1, le=65535)
    data_dir: Path = Path("/mnt/data")
    gpu_card_id: str = "0"
    gpu_render_device_id: str = "128"
    reserve_admin_cpu_core: bool = False
    appstor_user: str | None = None
    appstor_ssh_key_path: Path = Path("/opt/yag/yagsvc/.ssh/id_ed25519")
    aws_ecr_access_key: SecretStr | None = None
    aws_ecr_secret_key: SecretStr | None = None
    aws_ecr_region: str | None = None

    # jukebox: OVH (dedicated servers) and OpenStack (public cloud instances) APIs
    ovh_endpoint: str = "ovh-us"
    ovh_project_id: str | None = None
    ovh_application_key: SecretStr | None = None
    ovh_application_secret: SecretStr | None = None
    ovh_consumer_key: SecretStr | None = None
    os_auth_url: str | None = None
    os_identity_api_version: str = "3"
    os_username: str | None = None
    os_password: SecretStr | None = None
    os_user_domain_name: str = "Default"

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        normalized = value.upper()
        if normalized not in _VALID_LOG_LEVELS:
            msg = f"Invalid log level {value!r}; expected one of {sorted(_VALID_LOG_LEVELS)}."
            raise ValueError(msg)
        return normalized

    @field_validator("log_format", mode="before")
    @classmethod
    def _default_log_format(cls, value: str | None, info: ValidationInfo) -> str:
        if value is None:
            return "console" if info.data.get("environment") == "local" else "json"
        return value

    @property
    def sqlalchemy_dsn(self) -> str:
        """Return the database URL as a string suitable for SQLAlchemy."""
        password = quote(self.db_password.get_secret_value(), safe="")
        return f"postgresql+psycopg://{self.db_user}:{password}@{self.db_host}:{self.db_port}/{self.db_name}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance.

    The cache guarantees a single validated configuration object per process. Tests override it with
    ``get_settings.cache_clear()`` plus environment variables, or with FastAPI dependency overrides.
    """
    # pydantic-settings populates required fields from the environment at runtime,
    # which the static type checker cannot infer.
    return Settings()  # pyright: ignore[reportCallIssue]
