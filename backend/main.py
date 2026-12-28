import asyncio
import io
import numpy as np
import librosa
from scipy.signal import butter, sosfilt
from fastapi import FastAPI, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware

from hive_mind_ws import router as hive_mind_router, seed_ai_match

app = FastAPI(title="Shortcut Solver API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(hive_mind_router)

# Pre-compute bandpass filter once at startup (150Hz - 4000Hz for 16kHz audio)
SOS_FILTER = butter(4, [150, 4000], btype="bandpass", fs=16000, output="sos")


def fast_preprocess(y: np.ndarray, sr: int = 16000) -> np.ndarray:
    """Bandpass filter + peak normalization (<20ms on CPU)."""
    y_filt = sosfilt(SOS_FILTER, y)
    max_val = np.max(np.abs(y_filt))
    return y_filt / max_val if max_val > 0 else y_filt


def time_stretch_fast(y: np.ndarray, rate: float) -> np.ndarray:
    """Fast resampling-based speed shift (changes pitch + tempo together like a DJ)."""
    if rate == 1.0:
        return y
    indices = np.round(np.arange(0, len(y), rate)).astype(int)
    indices = indices[indices < len(y)]
    return y[indices]


async def query_recognizer(audio_bytes: bytes, label: str) -> dict | None:
    """
    Placeholder for ACRCloud / ShazamIO / local SQLite fingerprint lookup.
    Return format: {"title": str, "artist": str, "source": str, "confidence": int, "variant": str}
    """
    await asyncio.sleep(0.05)
    return None


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/solve")
async def solve_shortcut(
    file: UploadFile = File(...),
    room_id: str = Query(default="kiis_shortcut_live"),
    slot_index: int = Query(default=0, ge=0, le=2),
):
    raw_bytes = await file.read()
    y, sr = librosa.load(io.BytesIO(raw_bytes), sr=16000, mono=True)
    y_clean = fast_preprocess(y, sr)

    variants = {
        "normal_1.0x": time_stretch_fast(y_clean, 1.0),
        "slowed_0.85x": time_stretch_fast(y_clean, 0.85),
        "fast_1.15x": time_stretch_fast(y_clean, 1.15),
    }

    tasks = [
        asyncio.create_task(query_recognizer(v.tobytes(), name))
        for name, v in variants.items()
    ]

    best_match = None
    for coro in asyncio.as_completed(tasks):
        result = await coro
        if result and result.get("confidence", 0) >= 80:
            best_match = result
            for t in tasks:
                t.cancel()
            break
        elif result and (not best_match or result["confidence"] > best_match["confidence"]):
            best_match = result

    if best_match and best_match.get("confidence", 0) >= 70:
        await seed_ai_match(
            room_id=room_id,
            slot_index=slot_index,
            title=best_match["title"],
            artist=best_match["artist"],
            source=best_match.get("source", "shazamio"),
            confidence=int(best_match["confidence"]),
        )

    return {"match": best_match, "status": "ok" if best_match else "no_match"}
