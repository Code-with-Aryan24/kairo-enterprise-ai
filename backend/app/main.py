from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.database.enterprise_runtime import EnterpriseDatabaseError
from app.database.knowledge_runtime import KnowledgeDatabaseError
from app.database.persistence_runtime import PersistenceDatabaseError
from fastapi.middleware.cors import CORSMiddleware

from app.api.documents import router as documents_router
from app.api.search import router as search_router
from app.api.routes import router
from app.api.health import router as health_router
from app.api.chat import router as chat_router
from app.api.analytics import router as analytics_router
from app.api.enterprise import router as enterprise_router


app = FastAPI(
    title="KAIRO Enterprise AI Platform",
    description="The Right Intelligence. At The Right Time.",
    version="0.1.0"
)


@app.exception_handler(EnterpriseDatabaseError)
async def enterprise_database_unavailable(request: Request, exc: EnterpriseDatabaseError):
    return JSONResponse(
        status_code=503,
        content={"detail": "Enterprise database is currently unavailable."},
    )


@app.exception_handler(KnowledgeDatabaseError)
async def knowledge_database_unavailable(request: Request, exc: KnowledgeDatabaseError):
    return JSONResponse(
        status_code=503,
        content={"detail": "Knowledge database is currently unavailable."},
    )


@app.exception_handler(PersistenceDatabaseError)
async def persistence_database_unavailable(request: Request, exc: PersistenceDatabaseError):
    return JSONResponse(
        status_code=503,
        content={"detail": "Persistence database is currently unavailable."},
    )


# Allow React frontend to access the backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register API routes
app.include_router(router)
app.include_router(health_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(chat_router)
app.include_router(analytics_router)
app.include_router(enterprise_router)
