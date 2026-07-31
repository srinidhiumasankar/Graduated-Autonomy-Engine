from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.action_routes import router as action_router
from app.api.dashboard_routes import router as dashboard_router
from app.api.execution_routes import router as execution_router
from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.database.base import Base
from app.database.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger = get_logger(__name__)
    Base.metadata.create_all(bind=engine)
    logger.info("Graduated Autonomy Engine started successfully.")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": settings.VERSION,
    }

# Static files (CSS, JS, images)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Routers — dashboard first so / redirect is registered early
app.include_router(dashboard_router)
app.include_router(action_router)
app.include_router(execution_router)
