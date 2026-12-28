import asyncio
import io
import librosa
import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from scipy.signal import butter, sosfilt
from shazamio import Shazam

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

SOS_FILTER = butter(4, [150, 4000], btype="bandpass", fs=16000, output="sos")
shazam = Shazam()


def fast_preprocess(y: np.ndarray, sr: int = 16000) -> np.ndarray:
    y_filt = sosfilt(SOS_FILTER, y)
    max_val = np.max(np.abs(y_filt))
    return y_filt / max_val if max_val > 0 else y_filt


def time_stretch_fast(y: np.ndarray, rate: float) -> np.ndarray:
    if rate == 1.0:
        return y
    indices = np.round(np.arange(0, len(y), rate)).astype(int)
    indices = indices[indices < len(y)]
    return y[indices]


def to_wav_bytes(y: np.ndarray, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, y, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


async def query_shazam(wav_bytes: bytes, label: str) -> dict | None:
    try:
        out = await shazam.recognize(wav_bytes)
        track = out.get("track")
        if track:
            return {
                "title": track.get("title", "Unknown"),
                "artist": track.get("subtitle", "Unknown"),
                "source": "shazamio",
                "confidence": 90,
                "variant": label,
            }
    except Exception:
        pass
    return None


async def solve_segment(y_seg: np.ndarray, sr: int, room_id: str, slot_index: int) -> dict | None:
    if len(y_seg) < sr * 0.4:
        return None
    variants = {
        "normal_1.0x": to_wav_bytes(time_stretch_fast(y_seg, 1.0), sr),
        "slowed_0.85x": to_wav_bytes(time_stretch_fast(y_seg, 0.85), sr),
        "fast_1.15x": to_wav_bytes(time_stretch_fast(y_seg, 1.15), sr),
    }
    tasks = [
        asyncio.create_task(query_shazam(wav, name))
        for name, wav in variants.items()
    ]
    best_match = None
    for coro in asyncio.as_completed(tasks):
        result = await coro
        if result:
            best_match = result
            for t in tasks:
                t.cancel()
            break
    if best_match:
        await seed_ai_match(
            room_id=room_id,
            slot_index=slot_index,
            title=best_match["title"],
            artist=best_match["artist"],
            source=best_match["source"],
            confidence=best_match["confidence"],
        )
    return best_match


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
    best_match = await solve_segment(y_clean, sr, room_id, slot_index)
    return {"match": best_match, "status": "ok" if best_match else "no_match"}


@app.post("/solve_all")
async def solve_all_shortcut(
    file: UploadFile = File(...),
    room_id: str = Query(default="kiis_shortcut_live"),
):
    """Split one audio recording into 3 segments and solve all 3 songs in parallel."""
    raw_bytes = await file.read()
    y, sr = librosa.load(io.BytesIO(raw_bytes), sr=16000, mono=True)
    y_clean = fast_preprocess(y, sr)

    segments = np.array_split(y_clean, 3)
    results = await asyncio.gather(
        solve_segment(segments[0], sr, room_id, 0),
        solve_segment(segments[1], sr, room_id, 1),
        solve_segment(segments[2], sr, room_id, 2),
    )

    matches = [
        {"slot_index": i, "label": f"Song {i + 1}", "match": results[i]}
        for i in range(3)
    ]
    found_count = sum(1 for r in results if r is not None)
    return {
        "status": "ok" if found_count > 0 else "no_match",
        "found_count": found_count,
        "matches": matches,
    }
