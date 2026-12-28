import asyncio
import io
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
    """Bandpass filter + peak normalization (<20ms on CPU)."""
    y_filt = sosfilt(SOS_FILTER, y)
    max_val = np.max(np.abs(y_filt))
    return y_filt / max_val if max_val > 0 else y_filt


def to_wav_bytes(y: np.ndarray, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, y, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


async def query_shazam(wav_bytes: bytes, label: str = "1.0x") -> dict | None:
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
    y, sr = sf.read(io.BytesIO(raw_bytes), dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    y_clean = fast_preprocess(y, sr)
    wav = to_wav_bytes(y_clean, sr)

    try:
        best_match = await asyncio.wait_for(query_shazam(wav, "1.0x"), timeout=12.0)
    except asyncio.TimeoutError:
        best_match = None

    if best_match:
        await seed_ai_match(
            room_id=room_id,
            slot_index=slot_index,
            title=best_match["title"],
            artist=best_match["artist"],
            source=best_match["source"],
            confidence=best_match["confidence"],
        )

    return {"match": best_match, "status": "ok" if best_match else "no_match"}


@app.post("/solve_all")
async def solve_all_shortcut(
    file: UploadFile = File(...),
    room_id: str = Query(default="kiis_shortcut_live"),
):
    """Split one recording into 3 equal segments and run 3 parallel Shazam calls with 12s timeout."""
    raw_bytes = await file.read()
    y, sr = sf.read(io.BytesIO(raw_bytes), dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    y_clean = fast_preprocess(y, sr)

    segments = np.array_split(y_clean, 3)

    async def safe_solve(seg: np.ndarray, idx: int) -> dict | None:
        if len(seg) < sr * 0.4:
            return None
        wav = to_wav_bytes(seg, sr)
        try:
            res = await asyncio.wait_for(query_shazam(wav, "1.0x"), timeout=12.0)
            if res:
                await seed_ai_match(
                    room_id=room_id,
                    slot_index=idx,
                    title=res["title"],
                    artist=res["artist"],
                    source=res["source"],
                    confidence=res["confidence"],
                )
            return res
        except Exception:
            return None

    results = await asyncio.gather(
        safe_solve(segments[0], 0),
        safe_solve(segments[1], 1),
        safe_solve(segments[2], 2),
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
