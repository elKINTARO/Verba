import asyncio
import logging
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.observability import init_sentry
from app.api.routes import (
    admin,
    attachments,
    auth,
    chats,
    contacts,
    content_reports,
    devices,
    translation_reports,
    users,
    voice,
)
from app.api.web import API_SECURITY_HEADERS, mount_web_client
from app.api.ws import routes as ws_routes
from app.core.tasks import supervise
from app.services.attachments import reap_orphan_attachments
from app.services.presence import presence_heartbeat, run_fanout
from app.services.push import check_push_receipts
from app.services.transcription.factory import create_transcriber
from app.services.transcription.worker import reap_stale_transcriptions, run_transcription_worker
from app.services.translation.metrics import run_summary_loop
from app.services.documents.worker import reap_stale_documents, run_document_worker
from app.services.translation.worker import (
    build_provider,
    reap_stale_translations,
    run_translation_worker,
)


init_sentry()


logger = logging.getLogger(__name__)


def build_transcriber():
    """None when speech recognition is off or cannot be set up: a recogniser that is
    misconfigured takes its own loops with it, not the chat and the API."""
    if not settings.stt_provider:
        return None
    try:
        return create_transcriber()
    except ValueError:
        logger.exception("speech recognition could not be set up; it stays off")
        return None


def serves_api(role: str) -> bool:
    return role in ("all", "api")


def runs_workers(role: str) -> bool:
    return role in ("all", "worker")


def background_plan(role: str, provider, transcriber=None) -> list[tuple[str, object]]:
    """Which loops this process owns, as (name, factory) — no tasks started.

    Split so the deployment can be split. The API half owns everything that talks
    to sockets it holds locally; the worker half owns the queue. `provider` is
    None when translation could not be configured, which leaves out the loops that
    would spin on work they cannot do rather than starting them anyway.

    Housekeeping goes to the worker half too, and for a different reason: there is one
    worker and there can be several API instances, so anything that walks the whole
    table would otherwise be done by each of them at once.

    A plain list so the decision can be tested without a running event loop.
    """
    plan: list[tuple[str, object]] = []
    if serves_api(role):
        plan += [
            ("presence_heartbeat", presence_heartbeat),
            ("fanout", run_fanout),
            ("presence_snapshots", ws_routes.refresh_presence_snapshots),
        ]
    if runs_workers(role):
        plan.append(("push_receipts", check_push_receipts))
    if runs_workers(role) and settings.storage_provider:
        plan.append(("attachment_reaper", reap_orphan_attachments))
    if runs_workers(role) and provider is not None:
        plan.append(("translation_metrics", run_summary_loop))
        plan.append(("translation_reaper", reap_stale_translations))
        plan += [
            (f"translation_worker_{i}", partial(run_translation_worker, provider))
            for i in range(settings.translation_workers)
        ]
    if runs_workers(role) and provider is not None and settings.storage_provider:
        plan.append(("document_reaper", reap_stale_documents))
        plan.append(("document_worker", partial(run_document_worker, provider)))
    if runs_workers(role) and transcriber is not None and settings.storage_provider:
        plan.append(("transcription_reaper", reap_stale_transcriptions))
        plan.append(("transcription_worker", partial(run_transcription_worker, transcriber)))
    return plan


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.demo_verification_code:
        logger.warning(
            "DEMO MODE IS ON: every phone number accepts one fixed verification code. "
            "Anyone who knows a number can sign in as that person. "
            "Clear DEMO_VERIFICATION_CODE the moment the demo is over."
        )
    provider = build_provider() if runs_workers(settings.role) else None
    transcriber = build_transcriber() if runs_workers(settings.role) else None
    plan = background_plan(settings.role, provider, transcriber)
    logger.info("starting as role=%s with %s background loop(s)", settings.role, len(plan))
    tasks = [asyncio.create_task(supervise(name, factory)) for name, factory in plan]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()


def _docs_config(environment: str) -> dict:
    """Interactive docs map the whole attack surface — on ONLY in development.

    Allow-list, not deny-list: this used to switch off for "production" alone, which
    quietly exposed the docs for any other value. That is not hypothetical — the
    production guard demands a real SMS gateway, so a demo deployment that has none
    must run under some other environment name, and it is reachable from the
    internet. Auth still guards every endpoint; there is just no reason to hand out
    the map.
    """
    if environment == "development":
        return {}
    return {"docs_url": None, "redoc_url": None, "openapi_url": None}


app = FastAPI(title="Verba", lifespan=lifespan, **_docs_config(settings.environment))
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_exception_handlers(app)


@app.middleware("http")
async def _security_headers(request, call_next):
    """The same headers the web client is served with, on every other response too.

    They used to hang off `SpaStaticFiles`, so the HTML was protected and the API was
    bare — including the error bodies and every JSON reply. `setdefault`, so the static
    mount keeps its own copy and its CSP.
    """
    response = await call_next(request)
    for name, value in API_SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response

API_PREFIX = "/api"

if serves_api(settings.role):
    app.include_router(admin.router, prefix=API_PREFIX)
    if settings.storage_provider:
        app.include_router(attachments.router, prefix=API_PREFIX)
        app.include_router(voice.router, prefix=API_PREFIX)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(users.router, prefix=API_PREFIX)
    app.include_router(chats.router, prefix=API_PREFIX)
    app.include_router(contacts.router, prefix=API_PREFIX)
    app.include_router(content_reports.router, prefix=API_PREFIX)
    app.include_router(devices.router, prefix=API_PREFIX)
    app.include_router(translation_reports.router, prefix=API_PREFIX)
    app.include_router(ws_routes.router, prefix=API_PREFIX)


@app.get("/health")
async def health():
    """Is this process alive. Nothing else, and deliberately nothing else.

    It used to open a database connection and ping Redis on every call, then report
    each one separately. That was wrong twice. It answered "is your database up" to
    anybody on the internet, unauthenticated — small, but free reconnaissance. And the
    platform probes this path every few seconds, so every probe cost a connection and a
    round trip, while the answer changed nothing: a degraded reply still carried 200,
    so Render read it as healthy either way.

    A liveness probe is what the platform asks for. Whether a dependency is reachable
    belongs in the logs and in Sentry, where it is already, and where reading it
    requires being us.
    """
    return {"status": "ok"}


if serves_api(settings.role):
    mount_web_client(app, settings.web_dist_dir)
