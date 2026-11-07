import asyncio
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from database import Store
from vision import Pipeline

ROOT = Path(__file__).resolve().parent
store = Store()
pipeline = Pipeline(store)


@asynccontextmanager
async def lifespan(app):
    pipeline.start()
    try:
        yield
    finally:
        pipeline.stop()


app = FastAPI(lifespan=lifespan)
app.mount('/static', StaticFiles(directory=ROOT / 'static', check_dir=False), name='static')


@app.get('/')
def index():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/api/status')
def status():
    return pipeline.status()


def query_data(start_date, end_date, limit=20):
    try:
        return store.query(start_date, end_date, limit)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get('/api/dashboard')
def dashboard(start_date: date | None = None, end_date: date | None = None):
    return query_data(start_date, end_date)[0]


@app.get('/api/events')
def events(start_date: date | None = None, end_date: date | None = None,
           limit: int = Query(default=20, ge=1, le=100)):
    return query_data(start_date, end_date, limit)[1]


@app.post('/api/replay')
def replay():
    if not pipeline.start(replay=True):
        raise HTTPException(status_code=409, detail='Video belum selesai atau tidak dapat diputar ulang')
    return {'status': 'starting'}


@app.get('/api/stream')
async def stream():
    async def frames():
        while True:
            frame = pipeline.latest_frame
            if frame:
                yield b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + frame + b'\r\n'
            await asyncio.sleep(0.1)
    return StreamingResponse(frames(), media_type='multipart/x-mixed-replace; boundary=frame',
                             headers={'Cache-Control': 'no-store'})
