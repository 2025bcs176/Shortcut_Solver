import asyncio
import io
import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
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

shazam = Shazam()


def to_wav_bytes(y: np.ndarray, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, y, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


async def query_shazam(wav_bytes: bytes, label: str = "raw") -> tuple[dict | None, str | None]:
    """Return (match_dict, error_or_reason). Never silently swallows errors."""
    try:
        out = await shazam.recognize(wav_bytes)
        track = out.get("track")
        if track:
            return (
                {
                    "title": track.get("title", "Unknown"),
                    "artist": track.get("subtitle", "Unknown"),
                    "source": "shazamio",
                    "confidence": 90,
                    "variant": label,
                },
                None,
            )
        reason = f"empty_match (keys={list(out.keys())})"
        print(f"[Shazam] {label}: {reason}")
        return None, reason
    except Exception as e:
        err = f"{type(e).__name__}: {e}"
        print(f"[Shazam] {label} ERROR: {err}")
        return None, err


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/solve")
async def solve_shortcut(
    file: UploadFile = File(...),
    room_id: str = Query(default="kiis_shortcut_live"),
    slot_index: int = Query(default=0, ge=0, le=2),
):
    """Send raw uploaded audio directly to Shazam (no bandpass filter)."""
    raw_bytes = await file.read()
    try:
        best_match, err = await asyncio.wait_for(query_shazam(raw_bytes, "full_raw"), timeout=15.0)
    except asyncio.TimeoutError:
        best_match, err = None, "timeout_15s"

    if best_match:
        await seed_ai_match(
            room_id=room_id,
            slot_index=slot_index,
            title=best_match["title"],
            artist=best_match["artist"],
            source=best_match["source"],
            confidence=best_match["confidence"],
        )

    return {
        "match": best_match,
        "status": "ok" if best_match else "no_match",
        "debug": err,
    }


@app.post("/solve_all")
async def solve_all_shortcut(
    file: UploadFile = File(...),
    room_id: str = Query(default="kiis_shortcut_live"),
):
    """Split audio into 3 overlapping windows (0-50%, 25-75%, 50-100%) and send raw WAV to Shazam."""
    raw_bytes = await file.read()
    y, sr = sf.read(io.BytesIO(raw_bytes), dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)

    n = len(y)
    windows = [
        ("0-50%", y[: int(n * 0.50)]),
        ("25-75%", y[int(n * 0.25) : int(n * 0.75)]),
        ("50-100%", y[int(n * 0.50) :]),
    ]

    async def safe_solve(label: str, seg: np.ndarray, idx: int) -> tuple[dict | None, str | None]:
        if len(seg) < int(sr * 0.5):
            return None, "segment_too_short"
        wav = to_wav_bytes(seg, sr)
        try:
            res, err = await asyncio.wait_for(query_shazam(wav, f"slot{idx+1}_{label}"), timeout=12.0)
            if res:
                await seed_ai_match(
                    room_id=room_id,
                    slot_index=idx,
                    title=res["title"],
                    artist=res["artist"],
                    source=res["source"],
                    confidence=res["confidence"],
                )
            return res, err
        except asyncio.TimeoutError:
            print(f"[Shazam] slot{idx+1}_{label}: timeout_12s")
            return None, "timeout_12s"
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            print(f"[Shazam] slot{idx+1}_{label} ERROR: {err}")
            return None, err

    raw_results = await asyncio.gather(
        safe_solve(windows[0][0], windows[0][1], 0),
        safe_solve(windows[1][0], windows[1][1], 1),
        safe_solve(windows[2][0], windows[2][1], 2),
    )

    matches = [
        {
            "slot_index": i,
            "label": f"Song {i + 1}",
            "match": raw_results[i][0],
            "debug": raw_results[i][1],
        }
        for i in range(3)
    ]
    found_count = sum(1 for r, _ in raw_results if r is not None)
    return {
        "status": "ok" if found_count > 0 else "no_match",
        "found_count": found_count,
        "matches": matches,
    }
