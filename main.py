from pathlib import Path

from dotenv import load_dotenv

# Charger .env avant les imports qui lisent os.environ (ex. TESSERACT_CMD dans ocr.py)
load_dotenv(Path(__file__).resolve().parent / ".env")

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import medical, text_reader
from services.config import get_settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Valide la présence de la clé au démarrage
    get_settings()
    yield


app = FastAPI(title="Deep Notebooks API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(medical.router, prefix="/api")
app.include_router(text_reader.router, prefix="/api")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
