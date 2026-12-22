"""Traffic Inspector pages and authenticated local API."""

import asyncio
import csv
from contextlib import asynccontextmanager
from datetime import date, timezone
import os
from pathlib import Path
from secrets import token_urlsafe
import sqlite3
from typing import Annotated, Literal
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .auth import (
    Credentials,
    LOGIN_SECONDS,
    LoginBusy,
    MAX_PASSWORD_LENGTH,
    OperatorAuth,
    SESSION_SECONDS,
    Session,
    credentials_path,
    matching_token,
)
from .settings import Settings
from .store import Store
from .worker import Runtime, Worker


PACKAGE = Path(__file__).resolve().parent
SESSION_COOKIE = "traffic_session"
LOGIN_COOKIE = "traffic_login"
PAGES = {
    "/": ("Beranda", "beranda"),
    "/dashboard": ("Dashboard", "dashboard"),
    "/monitor": ("Monitor", "monitor"),
    "/riwayat": ("Riwayat", "riwayat"),
    "/sumber": ("Sumber", "sumber"),
    "/akun": ("Akun", "akun"),
}
VEHICLE_TYPES = {
    "car": "Mobil", "mobil": "Mobil", "motorcycle": "Motor", "motor": "Motor",
    "bus": "Bus", "truck": "Truk", "truk": "Truk",
}
CSV_FIELDS = (
    "id", "timestamp", "vehicle_type", "session_id", "track_id", "kind", "source_id",
    "source_name", "video_position_seconds", "speed_km_h", "speed_status",
)
SessionKind = Literal["live", "demo", "legacy"]
Point = tuple[Annotated[float, Field(ge=0, le=1)], Annotated[float, Field(ge=0, le=1)]]


class SourceChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: Literal["camera", "demo", "none"]


class CameraGeometry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: Literal["camera"]
    roi: Annotated[list[Point], Field(min_length=3, max_length=12)]
    counting_line: tuple[Point, Point]
    direction: Literal[-1, 1]


def next_page(value: str) -> str:
    if len(value) > 2048 or any(ord(character) < 32 for character in value) or value.startswith("//"):
        return "/"
    try:
        parsed = urlsplit(value)
    except ValueError:
        return "/"
    if parsed.path not in PAGES or parsed.scheme or parsed.netloc:
        return "/"
    return parsed.path + (f"?{parsed.query}" if parsed.query else "")


def event_filters(
    start_date: date | None = None,
    end_date: date | None = None,
    kind: SessionKind | None = None,
    vehicle_type: Annotated[str | None, Query(max_length=20)] = None,
    session_id: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
    start_at: AwareDatetime | None = None,
    end_at: AwareDatetime | None = None,
):
    validate_dates(start_date, end_date)
    validate_dates(start_at, end_at)
    if start_at and end_at and start_at == end_at:
        raise HTTPException(422, "Akhir interval harus setelah awal interval.")
    if vehicle_type is not None:
        vehicle_type = VEHICLE_TYPES.get(vehicle_type.lower())
        if vehicle_type is None:
            raise HTTPException(422, "Jenis kendaraan tidak dikenali.")
    return dict(
        start_date=start_date, end_date=end_date, kind=kind, vehicle_type=vehicle_type, session_id=session_id,
        start_at=start_at.astimezone(timezone.utc) if start_at else None,
        end_at=end_at.astimezone(timezone.utc) if end_at else None,
    )


def validate_dates(start_date: date | None, end_date: date | None) -> None:
    if any(value is not None and not 1970 <= value.year < 9999 for value in (start_date, end_date)):
        raise HTTPException(422, "Tanggal di luar rentang yang didukung.")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(422, "Tanggal mulai harus sebelum atau sama dengan tanggal selesai.")


def enabled_env(name: str) -> bool:
    return os.environ.get(name, "").lower() in {"1", "true", "yes", "on"}


def current_session(request: Request) -> Session | None:
    return request.app.state.auth.session(request.cookies.get(SESSION_COOKIE, ""))


def require_session(request: Request) -> Session:
    session = current_session(request)
    if session is None:
        raise HTTPException(401, "Masuk untuk melanjutkan.")
    return session


def require_csrf(request: Request, session: Annotated[Session, Depends(require_session)]) -> None:
    if not matching_token(session.csrf_token, request.headers.get("X-CSRF-Token", "")):
        raise HTTPException(403, "Halaman perlu dimuat ulang sebelum mencoba lagi.")


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


class CsvOutput:
    def write(self, value: str) -> str:
        return value


def create_app(
    settings: Settings | None = None,
    *,
    store: Store | None = None,
    runtime: Runtime | None = None,
    auth: OperatorAuth | None = None,
    local_worker: bool | None = None,
    secure_cookies: bool | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configuration = settings if settings is not None else Settings.from_env()
        use_local_worker = enabled_env("TRAFFIC_LOCAL_WORKER") if local_worker is None else local_worker
        app.state.store = store if store is not None else Store(configuration.database_path)
        app.state.runtime = runtime if runtime is not None else Runtime(configuration, app.state.store)
        app.state.auth = auth if auth is not None else OperatorAuth(Credentials.read(credentials_path(configuration.runtime_dir)))
        app.state.secure_cookies = enabled_env("TRAFFIC_SECURE_COOKIES") if secure_cookies is None else secure_cookies
        worker = Worker(configuration) if use_local_worker else None
        if worker is not None:
            worker.start()
        try:
            yield
        finally:
            if worker is not None:
                worker.stop()

    app = FastAPI(title="Traffic Inspector", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(directory=PACKAGE / "templates")
    app.mount("/static", StaticFiles(directory=PACKAGE / "static", check_dir=False), name="static")

    @app.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        else:
            # Browsers check for a newer file after each update of the device.
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(sqlite3.OperationalError)
    async def store_unavailable(request: Request, error: sqlite3.OperationalError):
        return JSONResponse({"detail": "Penyimpanan sedang tidak tersedia. Coba lagi."}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        details = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
        return JSONResponse({"detail": details}, status_code=422)

    def login_form(request: Request, destination: str, error: str | None = None, status: int = 200):
        csrf_token = token_urlsafe(32)
        response = templates.TemplateResponse(request, "login.html", {
            "title": "Masuk", "page": "masuk", "username": "", "csrf_token": csrf_token,
            "next": destination, "error": error,
        }, status_code=status)
        response.set_cookie(
            LOGIN_COOKIE, csrf_token, max_age=LOGIN_SECONDS, httponly=True, samesite="lax",
            path="/masuk", secure=request.app.state.secure_cookies,
        )
        return response

    @app.get("/masuk")
    def login(request: Request, next: str = "/"):
        destination = next_page(next)
        if current_session(request):
            return RedirectResponse(destination, status_code=303)
        if request.app.state.auth.credentials is None:
            return login_form(request, destination, "Akun operator belum disiapkan di server.", 503)
        return login_form(request, destination)

    @app.post("/masuk")
    def authenticate(
        request: Request,
        username: Annotated[str, Form(max_length=150)] = "",
        password: Annotated[str, Form(max_length=MAX_PASSWORD_LENGTH)] = "",
        csrf_token: Annotated[str, Form(max_length=128)] = "",
        next: Annotated[str, Form(max_length=2048)] = "/",
    ):
        destination = next_page(next)
        if not matching_token(request.cookies.get(LOGIN_COOKIE, ""), csrf_token):
            return login_form(request, destination, "Formulir kedaluwarsa. Silakan coba lagi.", 403)
        if request.app.state.auth.credentials is None:
            return login_form(request, destination, "Akun operator belum disiapkan di server.", 503)
        try:
            result = request.app.state.auth.sign_in(username.strip(), password)
        except LoginBusy:
            return login_form(request, destination, "Terlalu banyak percobaan. Coba lagi sebentar.", 429)
        if result is None:
            return login_form(request, destination, "Nama pengguna atau kata sandi salah.", 401)
        request.app.state.auth.sign_out(request.cookies.get(SESSION_COOKIE, ""))
        token, _ = result
        response = RedirectResponse(destination, status_code=303)
        response.set_cookie(
            SESSION_COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="lax",
            secure=request.app.state.secure_cookies,
        )
        response.delete_cookie(LOGIN_COOKIE, path="/masuk")
        return response

    @app.post("/keluar")
    def logout(request: Request, csrf_token: Annotated[str, Form(max_length=128)] = ""):
        session = require_session(request)
        if not matching_token(session.csrf_token, csrf_token):
            raise HTTPException(403, "Halaman perlu dimuat ulang sebelum keluar.")
        request.app.state.auth.sign_out(request.cookies.get(SESSION_COOKIE, ""))
        response = RedirectResponse("/masuk", status_code=303)
        response.delete_cookie(SESSION_COOKIE, secure=request.app.state.secure_cookies, httponly=True, samesite="lax")
        return response

    def render_landing(request: Request, session: Session | None):
        return templates.TemplateResponse(request, "landing.html", {
            "title": "Pemantauan Lalu Lintas Lokal",
            "page": "landing",
            "logged_in": session is not None,
            "username": session.username if session else "",
        })

    @app.get("/tentang")
    def about(request: Request):
        return render_landing(request, current_session(request))

    def page(request: Request):
        title, name = PAGES[request.url.path]
        session = current_session(request)
        if session is None:
            if request.url.path == "/":
                return render_landing(request, None)
            destination = request.url.path + (f"?{request.url.query}" if request.url.query else "")
            return RedirectResponse("/masuk?" + urlencode({"next": destination}), status_code=303)
        return templates.TemplateResponse(request, f"{name}.html", {
            "title": title, "page": name, "username": session.username, "csrf_token": session.csrf_token,
        })

    for page_path in PAGES:
        app.add_api_route(page_path, page, methods=["GET"])

    @app.get("/api/status", dependencies=[Depends(require_session)])
    def status(request: Request):
        result = request.app.state.runtime.status()
        session_id = result.get("session_id")
        session = request.app.state.store.session(session_id) if session_id is not None else None
        return {**result, "session": session}

    @app.get("/api/dashboard", dependencies=[Depends(require_session)])
    def dashboard(request: Request, start_date: date | None = None, end_date: date | None = None, kind: SessionKind = "live"):
        validate_dates(start_date, end_date)
        try:
            return request.app.state.store.dashboard(start_date, end_date, kind=kind)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/events", dependencies=[Depends(require_session)])
    def events(
        request: Request,
        filters: Annotated[dict, Depends(event_filters)],
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
    ):
        return request.app.state.store.events(**filters, limit=limit, offset=offset)

    @app.get("/api/events.csv", dependencies=[Depends(require_session)])
    def events_csv(request: Request, filters: Annotated[dict, Depends(event_filters)]):
        def rows():
            writer = csv.writer(CsvOutput())
            yield "\ufeff" + writer.writerow(CSV_FIELDS)
            for event in request.app.state.store.iter_events(**filters):
                yield writer.writerow(csv_cell(event.get(column)) for column in CSV_FIELDS)

        return StreamingResponse(rows(), media_type="text/csv", headers={
            "Content-Disposition": 'attachment; filename="traffic-inspector.csv"',
        })

    @app.get("/api/sessions", dependencies=[Depends(require_session)])
    def sessions(request: Request, kind: SessionKind | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 25):
        return request.app.state.store.sessions(kind=kind, limit=limit)

    @app.get("/api/sessions/{session_id}", dependencies=[Depends(require_session)])
    def session_info(request: Request, session_id: int):
        if not 1 <= session_id <= 2**63 - 1:
            raise HTTPException(404, "Sesi tidak ditemukan.")
        session = request.app.state.store.session(session_id)
        if session is None:
            raise HTTPException(404, "Sesi tidak ditemukan.")
        return session

    @app.get("/api/sources", dependencies=[Depends(require_session)])
    def sources(request: Request):
        return request.app.state.runtime.sources()

    @app.post("/api/source", status_code=202, dependencies=[Depends(require_csrf)])
    def change_source(request: Request, source: SourceChange):
        if not request.app.state.runtime.request_source(source.source_id):
            raise HTTPException(409, "Sumber ini belum tersedia di perangkat.")
        return {"status": "accepted", "source_id": source.source_id}

    @app.post("/api/source/config", status_code=202, dependencies=[Depends(require_csrf)])
    def save_geometry(request: Request, geometry: CameraGeometry):
        try:
            if request.app.state.runtime.save_geometry(**geometry.model_dump(mode="json")):
                return {"status": "accepted", "source_id": geometry.source_id}
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        raise HTTPException(409, "Siapkan kamera di perangkat sebelum menyimpan area hitung.")

    @app.post("/api/replay", status_code=202, dependencies=[Depends(require_csrf)])
    def replay(request: Request):
        if not request.app.state.runtime.request_replay():
            raise HTTPException(409, "Video belum selesai atau tidak dapat diputar ulang.")
        return {"status": "starting"}

    @app.get("/api/frame", dependencies=[Depends(require_session)])
    def frame(request: Request, annotations: bool = True):
        latest = request.app.state.runtime.frame(annotations=annotations)
        if latest is None:
            raise HTTPException(404, "Belum ada frame dari sumber aktif.")
        _, jpeg = latest
        return Response(jpeg, media_type="image/jpeg")

    @app.get("/api/stream", dependencies=[Depends(require_session)])
    async def stream(request: Request, annotations: bool = True):
        async def frames():
            previous_token = None
            while current_session(request) is not None:
                latest = await run_in_threadpool(request.app.state.runtime.frame, annotations=annotations)
                if latest is not None and latest[0] != previous_token:
                    previous_token, jpeg = latest
                    header = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpeg)
                    yield header + jpeg + b"\r\n"
                await asyncio.sleep(0.125)

        return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")

    return app
