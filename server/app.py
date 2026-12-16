from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from config.settings import PROJECT_ROOT, Settings, get_settings
from core.checkpoint import BaseCheckpointStore, create_checkpoint_store
from core.engine import GraphEngine
from core.llm import LLMClient
from core.observability import Tracer, create_tracer
from core.prompts import PromptManager
from core.registry import registry
from domain.graphs import build_graph, get_mock_llm_handler
from server.chat import router as chat_router
from server.dependencies import ServiceContainer
from server.middleware import (
    BaseSessionCancelManager,
    BaseSessionLockManager,
    InMemorySessionCancelManager,
    InMemorySessionLockManager,
    SessionConcurrencyLockMiddleware,
)
from server.resume import router as resume_router


def create_app(
    settings: Settings | None = None,
    *,
    mock_mode: bool | None = None,
    checkpoint_store: BaseCheckpointStore | None = None,
    tracer: Tracer | None = None,
    lock_manager: BaseSessionLockManager | None = None,
    cancel_manager: BaseSessionCancelManager | None = None,
    llm_client: LLMClient | None = None,
    auto_create_tables: bool = False,
) -> FastAPI:
    """构建 FastAPI 服务实例（支持生产 uvicorn 启动与单测依赖注入）。"""
    effective_settings = settings or get_settings()
    prompts = PromptManager(effective_settings.prompts_path)
    llm = llm_client or LLMClient.from_settings(
        effective_settings,
        mock_mode=mock_mode,
        mock_handler=get_mock_llm_handler(),
    )
    store = checkpoint_store or create_checkpoint_store(effective_settings)
    obs_tracer = tracer or create_tracer(effective_settings)
    session_locks = lock_manager or InMemorySessionLockManager()
    session_cancels = cancel_manager or InMemorySessionCancelManager()

    # 按需安全加载 extensions/（即使整个 extensions/ 目录被裁剪删除也不影响主服务运行）
    extension_manager: Any = None
    if effective_settings.enabled_extensions_list:
        try:
            from extensions.loader import load_enabled_extensions

            extension_manager = load_enabled_extensions(
                effective_settings,
                registry,
                prompts=prompts,
                tracer=obs_tracer,
            )
        except ImportError:
            extension_manager = None

    graph = build_graph()
    engine = GraphEngine(
        graph,
        llm=llm,
        registry=registry,
        prompts=prompts,
        max_steps=effective_settings.engine_max_steps,
        fallback_prompt_name="assistant",
        checkpoint_store=store,
        tracer=obs_tracer,
        before_run_hooks=(
            extension_manager.context.before_run_hooks if extension_manager is not None else None
        ),
        after_run_hooks=(
            extension_manager.context.after_run_hooks if extension_manager is not None else None
        ),
    )

    container = ServiceContainer(
        settings=effective_settings,
        prompts=prompts,
        llm=llm,
        checkpoint_store=store,
        tracer=obs_tracer,
        engine=engine,
        lock_manager=session_locks,
        cancel_manager=session_cancels,
        extension_manager=extension_manager,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.container = container
        effective_settings.data_path.mkdir(parents=True, exist_ok=True)
        prompts.reload()
        await store.initialize(auto_create_tables=auto_create_tables)
        if extension_manager is not None:
            await extension_manager.startup()
        try:
            yield
        finally:
            if extension_manager is not None:
                await extension_manager.shutdown()
            await store.close()
            obs_tracer.close()

    application = FastAPI(
        title="lk-agent-runtime API Server",
        version="0.2.0",
        description="轻量自研图编排 Agent 服务：SSE 流式对话、Checkpoint 持久化、人工审批恢复与同会话并发锁。",
        lifespan=lifespan,
    )
    application.state.container = container

    # 注册纯 ASGI 同会话并发锁中间件（不缓冲 SSE，且全流式生命周期持锁）
    application.add_middleware(
        SessionConcurrencyLockMiddleware,
        lock_manager=session_locks,
        wait_seconds=effective_settings.session_lock_wait_seconds,
    )

    # 按需挂载纯 ASGI CORS 中间件（位于最外层，不缓冲 SSE 且确保 409 冲突响应也携带 CORS 头）
    if effective_settings.cors_origins_list:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=effective_settings.cors_origins_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["*"],
            expose_headers=["X-Session-Id", "X-Trace-Id", "X-Session-Lock", "X-Approval-Id"],
        )

    application.include_router(chat_router)
    application.include_router(resume_router)

    @application.get("/health", tags=["system"])
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "lk-agent-runtime",
            "app_env": effective_settings.app_env,
            "llm_mock_mode": llm.mock_mode,
            "checkpoint_backend": effective_settings.checkpoint_backend,
            "tracing_enabled": obs_tracer.enabled,
            "tracing_backend": obs_tracer.effective_backend,
            "tracing_degraded": obs_tracer.degraded,
            "enabled_extensions": effective_settings.enabled_extensions_list,
            "loaded_extensions": (
                extension_manager.summary() if extension_manager is not None else []
            ),
            "active_locked_sessions": session_locks.active_sessions(),
        }

    dist = PROJECT_ROOT / "web" / "dist"
    index = dist / "index.html"
    if index.is_file():
        if (dist / "assets").is_dir():
            application.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        # 只接管页面导航的 404，保留 API、静态资源和方法不匹配的原始响应。
        @application.exception_handler(404)
        async def spa_fallback(request: Request, exc: HTTPException) -> Response:
            prefix = request.url.path.split("/", 2)[1]
            if request.method in {"GET", "HEAD"} and prefix not in {"api", "assets"}:
                return FileResponse(index, headers={"Cache-Control": "no-cache"})
            return await http_exception_handler(request, exc)

    return application


# 供 `uv run uvicorn server.app:app --reload` 直接加载的默认 ASGI 实例
app = create_app()
