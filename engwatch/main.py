import asyncio, json, os
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Optional, List
from urllib.parse import urlsplit
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from .adapters import Hydra, Jira, Versions, MockClients
from .auth import Auth
from .engine import KEY
from .models import Visibility, User, TriageCase
from .service import Service
from .store import Store, prefs

ROOT = Path(__file__).resolve().parent.parent


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Optional[str] = Field(None, max_length=40)


class Draft(Body):
    visibility: Visibility
    text: Optional[str] = Field(None, max_length=8000)


class Update(Draft):
    text: str = Field(min_length=1, max_length=8000)
    preview_hash: str = Field(min_length=32, max_length=128)
    confirmed: StrictBool


class Preference(BaseModel):
    target: Optional[str] = Field(None, max_length=100)


def create_app(db_url=None, demo=None, public=None):
    mode = os.getenv("ENGWATCH_MODE", "demo")
    if mode not in {"demo", "live"}:
        raise ValueError("Invalid ENGWATCH_MODE")
    demo = (mode == "demo") if demo is None else demo
    url = (
        db_url
        or os.getenv("DATABASE_URL")
        or ("sqlite:///engwatch-demo.db" if demo else "")
    )
    if not demo and not url.startswith("postgresql+psycopg://"):
        raise ValueError("Live mode requires PostgreSQL")
    store = Store(url)
    versions = Versions(store)
    auth = Auth(demo)
    if demo:
        cases = jira = MockClients(store)
    else:
        cases = Hydra(os.environ["HYDRA_GATEWAY_URL"], os.environ["HYDRA_TOKEN"])
        jira = Jira(
            os.environ["JIRA_URL"],
            os.environ["JIRA_TOKEN"],
            json.loads(os.environ["JIRA_PROJECT_PRODUCTS"]),
        )
    public = (
        (os.getenv("ALLOW_PUBLIC", "false").lower() == "true")
        if public is None
        else public
    )
    svc = Service(
        cases, jira, versions, store, public, KEY if demo else jira.key_pattern
    )

    @asynccontextmanager
    async def lifespan(app):
        store.init(install=demo)
        versions.load(
            os.getenv("RELEASE_MAP", str(ROOT / "config/demo-releases.json"))
            if demo
            else os.environ["RELEASE_MAP"]
        )

        async def refresh():
            while True:
                await asyncio.sleep(60)
                await asyncio.to_thread(svc.refresh_active)

        task = asyncio.create_task(refresh())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        if not demo:
            cases.http.close()
            jira.http.close()
        store.engine.dispose()

    app = FastAPI(
        title="EngWatch",
        version="1.0",
        lifespan=lifespan,
        docs_url="/docs" if demo else None,
        redoc_url=None,
    )
    app.state.svc = svc
    app.state.auth = auth

    @app.middleware("http")
    async def protect(request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method not in {"HEAD", "GET", "OPTIONS"}
            and origin
            and urlsplit(origin).netloc != request.headers.get("host")
        ):
            return JSONResponse({"detail": "Cross-origin mutation rejected."}, 403)
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["X-Frame-Options"] = "DENY"
        if not request.url.path.startswith("/assets/"):
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.exception_handler(ValidationError)
    async def malformed(request, exc):
        return JSONResponse(
            {"detail": "Invalid upstream data; review is blocked."}, 502
        )

    @app.exception_handler(KeyError)
    async def absent(request, exc):
        return JSONResponse({"detail": "Upstream record not available."}, 502)

    @app.get("/auth/config")
    def auth_config():
        return {
            "demo": demo,
            **(
                {}
                if demo
                else {
                    "issuer": auth.issuer,
                    "client_id": auth.client,
                    "scope": os.getenv("OIDC_SCOPES", "openid profile engwatch"),
                }
            ),
        }

    def support_only(u: User = Depends(auth)):
        if not u.support_access:
            raise HTTPException(403, "Support access required.")
        return u

    @app.get("/engineering/triage", response_model=List[TriageCase])
    def engineering_triage(refresh: bool = False, u: User = Depends(auth)):
        return svc.triage(u, fresh=refresh)

    @app.get("/me")
    def me(u: User = Depends(auth)):
        row = store.get(prefs, u.sub)
        return {
            "user": u.model_dump(exclude={"triage_owners"}),
            "public_enabled": public and u.support_access,
            "versions": versions.versions(),
            "target": json.loads(row["value"]) if row else None,
            "demo": demo,
        }

    @app.put("/me/preferences")
    def preferences(b: Preference, u: User = Depends(support_only)):
        if b.target and b.target not in [
            f"{p} {v}" for p, vs in versions.versions().items() for v in vs
        ]:
            raise HTTPException(422, "Unknown release")
        store.put(prefs, u.sub, value=json.dumps(b.target))
        return {"target": b.target}

    @app.get("/cases/woe")
    def cases_list(
        target: Optional[str] = None,
        refresh: bool = False,
        u: User = Depends(support_only),
    ):
        return svc.listing(u, target, refresh)

    @app.post("/cases/{n}/evaluate")
    def check(n: str, b: Body, u: User = Depends(support_only)):
        return svc.resolve(svc.access(u, n), n, b.version, True)

    @app.post("/cases/{n}/draft")
    def draft(n: str, b: Draft, u: User = Depends(support_only)):
        return svc.review(u, n, b)

    @app.post("/cases/{n}/update")
    def post(n: str, b: Update, u: User = Depends(support_only)):
        if not b.confirmed:
            raise HTTPException(422, "Explicit confirmation is required.")
        return svc.review(u, n, b, True)

    @app.get("/audit")
    def audit(u: User = Depends(support_only)):
        return store.audit(list(svc.scope(u)))

    dist = ROOT / "frontend/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="dashboard")
    return app


app = create_app()
