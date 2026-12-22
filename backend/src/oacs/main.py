"""FastAPI application factory.

Run with ``uvicorn oacs.main:create_app --factory`` so importing this module has no side effects.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from oacs import __doc__ as description
from oacs.api.health import router as health_router
from oacs.api.router import api_router
from oacs.core.db import create_engine, create_session_factory
from oacs.core.errors import register_error_handlers
from oacs.core.logging import configure_logging
from oacs.core.realtime import ConnectionManager, PostgresEventListener
from oacs.core.request_id import REQUEST_ID_HEADER, RequestIdMiddleware
from oacs.core.signed_links import LinkSigner
from oacs.core.storage import create_storage
from oacs.services.auth.sso import SsoClient
from oacs.services.demo.ai_jobs import DemoAi
from oacs.services.demo.holding import Holding
from oacs.services.demo.media import BrowserSafeMedia
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.retrain_jobs import Retraining
from oacs.services.demo.store import DemoStore
from oacs.services.demo.uploads import Uploads
from oacs.services.training.label_studio import LabelStudio
from oacs.settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_output=settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.storage = create_storage(settings.media_root)

        # Used by the readiness check; Celery keeps its own broker connection.
        app.state.redis = redis.from_url(settings.redis_url.get_secret_value())

        app.state.ws_manager = ConnectionManager()
        listener = PostgresEventListener(settings.libpq_dsn, app.state.ws_manager)
        if settings.realtime_enabled:
            listener.start()
        scheduler = (
            asyncio.create_task(
                app.state.demo_retraining.run_scheduler(app.state.demo_store.all_views)
            )
            if settings.retrain_scheduler_enabled
            else None
        )
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await scheduler
            await app.state.demo_retraining.shutdown()
            await app.state.demo_ai.shutdown()
            await listener.stop()
            await app.state.redis.aclose()
            await engine.dispose()

    app = FastAPI(
        title="OACS API",
        description=description or "",
        version="0.1.0",
        lifespan=lifespan,
        # Do not publish interactive docs in production.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.settings = settings
    app.state.link_signer = LinkSigner(settings.media_signing_key.get_secret_value())
    app.state.sso = SsoClient(settings)
    app.state.label_studio = LabelStudio(
        settings.label_studio_url, settings.label_studio_api_token.get_secret_value()
    )
    # The demo files under data/: read on first use, and empty if they are not there.
    demo_paths = DemoPaths.from_settings(settings)
    app.state.demo_store = DemoStore(demo_paths)
    app.state.demo_media = BrowserSafeMedia(demo_paths)
    # AI workers and background jobs: started on first use, stopped at shutdown.
    app.state.demo_ai = DemoAi(demo_paths, app.state.demo_store)
    app.state.demo_retraining = Retraining(demo_paths, app.state.demo_store)
    app.state.demo_holding = Holding(demo_paths)
    app.state.demo_uploads = Uploads(demo_paths)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["*"],
            expose_headers=[REQUEST_ID_HEADER],
        )
    # Added last so it is outermost: every response, errors included, gets the ID.
    app.add_middleware(RequestIdMiddleware)

    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(api_router)
    return app
