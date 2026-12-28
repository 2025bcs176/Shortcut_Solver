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
# Limit concurrent Shazam calls to 2 to avoid Render CPU throttling & rate-limits
SHAZAM_SEM = asyncio.Semaphore(2)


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


def make_sliding_windows(y: np.ndarray, sr: int, win_sec: float = 3.0) -> list[tuple[str, np.ndarray]]:
    """Create 3 overlapping 3.0s sliding windows across a ~6s recording (0-3s, 1.5-4.5s, 3-6s)."""
    n = len(y)
    win_len = int(sr * win_sec)
    if n <= win_len:
        return [("0.0-end", y)]

    max_start = n - win_len
    starts = [0, max_start // 2, max_start]
    windows = []
    for i, s in enumerate(starts):
        e = min(n, s + win_len)
        label = f"w{i+1}_{s/sr:.1f}-{e/sr:.1f}s"
        windows.append((label, y[s:e]))
    return windows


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
    async with SHAZAM_SEM:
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
    """Sweep 3 overlapping 3.0s windows with Semaphore(2) and 15s timeout, then deduplicate into Songs 1-3."""
    raw_bytes = await file.read()
    y, sr = sf.read(io.BytesIO(raw_bytes), dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)

    windows = make_sliding_windows(y, sr, win_sec=3.0)

    async def safe_solve(label: str, seg: np.ndarray) -> tuple[str, dict | None, str | None]:
        if len(seg) < int(sr * 0.5):
            return label, None, "segment_too_short"
        wav = to_wav_bytes(seg, sr)
        async with SHAZAM_SEM:
            try:
                res, err = await asyncio.wait_for(query_shazam(wav, label), timeout=15.0)
                return label, res, err
            except asyncio.TimeoutError:
                print(f"[Shazam] {label}: timeout_15s")
                return label, None, "timeout_15s"
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
                print(f"[Shazam] {label} ERROR: {err}")
                return label, None, err

    raw_results = await asyncio.gather(
        *[safe_solve(label, seg) for label, seg in windows]
    )

    seen = set()
    unique_matches = []
    first_debug = None
    for label, res, err in raw_results:
        if res:
            key = (res["title"].strip().lower(), res["artist"].strip().lower())
            if key not in seen:
                seen.add(key)
                unique_matches.append(res)
        elif first_debug is None and err:
            first_debug = f"{label}: {err}"

    slot_payload = []
    for i in range(3):
        m = unique_matches[i] if i < len(unique_matches) else None
        if m:
            await seed_ai_match(
                room_id=room_id,
                slot_index=i,
                title=m["title"],
                artist=m["artist"],
                source=m["source"],
                confidence=m["confidence"],
            )
        slot_payload.append(
            {
                "slot_index": i,
                "label": f"Song {i + 1}",
                "match": m,
                "debug": None if m else first_debug,
            }
        )

    found_count = len(unique_matches[:3])
    return {
        "status": "ok" if found_count > 0 else "no_match",
        "found_count": found_count,
        "matches": slot_payload,
    }
