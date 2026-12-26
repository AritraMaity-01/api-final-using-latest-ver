from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import auth, model
from .config import settings
from .database import engine
from .router import inspector, scan, vote


# CHANGED:
#   1. Removed duplicate imports (`inspector` was imported twice, `auth` was imported twice, and `app_api.*` was
#      mixed with relative `.` imports).
#   2. Moved `model.Base.metadata.create_all(bind=engine)` out of module import scope into a FastAPI `lifespan`
#      context manager, and added `engine.dispose()` on shutdown.
# WHY: Running `create_all()` at import time tries to connect to PostgreSQL just by importing `api_1st.py` (which
#      breaks unit tests, OpenAPI export, and linters when DB isn't running). FastAPI's `lifespan` is the modern
#      replacement for both import-time DB calls and the deprecated `@app.on_event("startup"/"shutdown")` hooks.
# BEHIND THE HOOD: When `uvicorn` starts the ASGI app, it enters `lifespan(app)` once before accepting HTTP traffic
#                  (creating missing tables idempotently via `CREATE TABLE IF NOT EXISTS`). On shutdown (Ctrl+C /
#                  SIGTERM), execution resumes after `yield` and `engine.dispose()` closes all pooled TCP sockets cleanly.
@asynccontextmanager
async def lifespan(_app: FastAPI):
    model.Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()


app = FastAPI(
    title="Product Inspection API",
    version="0.2.0",
    lifespan=lifespan,
)

# CHANGED: Connected `allow_origins` to `settings.cors_origins` instead of leaving `origins = ["https://www.google.com"]`
#          as dead code while passing `allow_origins=["*"]` together with `allow_credentials=True`.
# WHY: Per the browser CORS specification, `allow_origins=["*"]` with `allow_credentials=True` is invalid/unsafe;
#      Starlette works around it by echoing any `Origin` header, effectively allowing ANY website to make credentialed
#      requests to your API.
# BEHIND THE HOOD: `CORSMiddleware` intercepts browser `OPTIONS` preflight requests and incoming cross-origin requests,
#                  checks the `Origin` header against `settings.cors_origins`, and attaches `Access-Control-Allow-Origin`
#                  only for trusted origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Server is up and running send your request!"}


app.include_router(inspector.router)
app.include_router(scan.router)
app.include_router(auth.router)
# CHANGED: Imported `vote` from `.router` and registered `vote.router` on `app` (replacing `# app.include_router()`).
# WHY: This was the root cause of the `404 Not Found` error! Creating an `APIRouter` in `router/vote.py` only defines
#      routes on that router object; FastAPI does not know `/votes/` exists until `app.include_router(vote.router)`
#      copies those routes onto the main `FastAPI` application.
# BEHIND THE HOOD: `app.include_router(vote.router)` merges `vote.router.routes` (with prefix `/votes`) into
#                  `app.router.routes` so Starlette's URL dispatcher can match `POST /votes/` instead of returning 404.
app.include_router(vote.router)