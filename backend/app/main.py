import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.app.core.config import settings
from backend.app.core.database import init_db
from backend.app.api.routes.ingestion import router as ingestion_router
from backend.app.api.routes.context import router as context_router
from backend.app.api.routes.extraction import router as extraction_router
from backend.app.api.routes.normalization import router as normalization_router
from backend.app.api.routes.validation import router as validation_router
from backend.app.api.routes.knowledge_store import router as knowledge_store_router
from backend.app.api.routes.intelligence import router as intelligence_router
from backend.app.api.routes.product import router as product_router
from backend.app.api.routes.decisions import router as decisions_router
from backend.app.api.routes.history import router as history_router
from backend.app.api.routes.security import router as security_router
from backend.app.api.routes.graph import router as graph_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables on startup
    init_db()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Layers 1 to 8: Document Understanding, Context Preparation, AI Extraction, Normalization, Claim Validation, Unified Knowledge Store, Downstream Intelligence & Product Experiences of THE MISSING CONTEXT.",
    version="8.0.0",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API routers
app.include_router(ingestion_router, prefix=settings.API_V1_STR)
app.include_router(context_router, prefix=settings.API_V1_STR)
app.include_router(extraction_router, prefix=settings.API_V1_STR)
app.include_router(normalization_router, prefix=settings.API_V1_STR)
app.include_router(validation_router, prefix=settings.API_V1_STR)
app.include_router(knowledge_store_router, prefix=settings.API_V1_STR)
app.include_router(intelligence_router, prefix=settings.API_V1_STR)
app.include_router(product_router, prefix=settings.API_V1_STR)
app.include_router(decisions_router, prefix=settings.API_V1_STR)
app.include_router(history_router, prefix=settings.API_V1_STR)
app.include_router(security_router, prefix=settings.API_V1_STR)
app.include_router(graph_router, prefix=settings.API_V1_STR)


@app.get("/health", tags=["Health"])
def health_check():
    is_mock_llm = (
        settings.ENVIRONMENT.lower() != "production"
        and (settings.USE_MOCK_LLM or (settings.LLM_PROVIDER or "").lower() == "mock")
    )
    return {
        "status": "healthy",
        "service": "Organizational Memory and Intelligence System (Layers 1-8)",
        "version": "8.0.0",
        "environment": settings.ENVIRONMENT,
        "local_demo_mode": settings.ENVIRONMENT.lower() != "production" and settings.LOCAL_DEMO_MODE,
        "llm_provider": "mock" if is_mock_llm else settings.LLM_PROVIDER,
        "is_mock_llm": is_mock_llm,
    }


# Serve built frontend static files if present
frontend_dist = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend", "dist")
if os.path.exists(frontend_dist):
    app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dist, "assets")), name="static_assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = os.path.join(frontend_dist, full_path)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(frontend_dist, "index.html"))

