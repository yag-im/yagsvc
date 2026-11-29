"""Console entrypoint that runs the service under uvicorn.

Invoked as ``yagsvc`` (console script) or ``python -m yagsvc``. In
production it is wrapped by ``opentelemetry-instrument`` for zero-code tracing.
"""

import uvicorn

from yagsvc.core.config import get_settings
from yagsvc.core.logging import build_logging_config


def main() -> None:
    """Run the ASGI server with the application's structured logging configuration."""
    settings = get_settings()
    uvicorn.run(
        "yagsvc.main:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        log_config=build_logging_config(settings),
        access_log=False,
        server_header=False,
        timeout_graceful_shutdown=settings.graceful_shutdown_timeout_seconds,
    )


if __name__ == "__main__":
    main()
