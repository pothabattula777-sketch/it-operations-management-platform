from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import settings
from .database import engine
from .routers import analytics, auth, data, decisions, overview, process, projects, reports, tasks, workforce

app = FastAPI(title="IT Operations Management & Analytics Platform", version="0.4.0-m4")
@app.exception_handler(IntegrityError)
async def integrity_handler(request: Request, exc: IntegrityError):
    # Safety net: constraint violations that slipped past validation never become a 500.
    return JSONResponse(status_code=409, content={"detail": "Database constraint violated; the change was not saved."})


app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)
app.include_router(overview.router)
app.include_router(data.router)
app.include_router(projects.router)
app.include_router(tasks.router)
app.include_router(workforce.router)
app.include_router(process.router)
app.include_router(analytics.router)
app.include_router(decisions.router)
app.include_router(reports.router)


@app.get("/api/health")
def health():
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
