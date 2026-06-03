from fastapi import FastAPI
from contextlib import asynccontextmanager
from database import connect_db , close_db
from app.routers import calls


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    yield
    await close_db()


app = FastAPI(title="Voice Screening Agent", lifespan=lifespan)
app.include_router(calls.router, prefix="/calls", tags=["calls"])
