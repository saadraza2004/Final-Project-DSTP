from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.agents.graph import build_multi_agent_graph
from app.api.routes import router
from app.core.config import get_settings
from app.core.database import init_database


def create_app(checkpointer_override=None, llm_factory_override=None) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_database()
        if checkpointer_override is not None:
            app.state.graph = build_multi_agent_graph(
                checkpointer=checkpointer_override,
                llm_factory=llm_factory_override,
            )
            yield
        else:
            ckpt_path = str(settings.resolved_checkpoint_path)
            async with AsyncSqliteSaver.from_conn_string(ckpt_path) as checkpointer:
                app.state.graph = build_multi_agent_graph(
                    checkpointer=checkpointer,
                    llm_factory=llm_factory_override,
                )
                yield

    app = FastAPI(
        title="OpsPulse AI — LangGraph Multi-Agent Backend",
        version="1.0.0",
        description="Supervisor-Subagent E-Commerce Support & Operations API powered by LangGraph + Groq + FastAPI.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)
    return app


app = create_app()
