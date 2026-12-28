# Shortcut Solver

Fast, lightweight, zero-cost architecture for decoding **The Shortcut** (~3-second 3-song mashups) on **KIIS FM 100.9**, combining a sub-3-second FastAPI audio pipeline with a real-time Flutter **Hive Mind** collaboration board.

## Project Structure

```
shortcut_solver/
├── backend/
│   ├── main.py              # FastAPI app + /solve DSP pipeline & router mount
│   ├── hive_mind_ws.py      # WebSocket room manager, consensus lock & broadcast
│   └── requirements.txt     # Python dependencies
└── app/
    └── lib/
        ├── main.dart              # Flutter entry point
        ├── hive_mind_models.dart  # State models & WebSocket client
        └── hive_mind_board.dart   # 3-slot live upvote/downvote UI
```

## Quick Start

### 1. FastAPI Backend (Linux / Xubuntu)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
Find your LAN IP:
```bash
hostname -I | awk '{print $1}'
```

### 2. Flutter App (Android / Pixel 5)
```bash
flutter create app
cd app
flutter pub add web_socket_channel
```
Copy the files from `app/lib/` into your project's `lib/` folder, update `wsUrl` in `lib/main.dart` with your laptop's LAN IP, and enable cleartext traffic in `android/app/src/main/AndroidManifest.xml`:
```xml
<uses-permission android:name="android.permission.INTERNET" />
<application
    android:label="Shortcut Solver"
    android:usesCleartextTraffic="true" ...>
```
Run on your device:
```bash
flutter run
```

### 3. Consensus Rules
Each of the 3 song slots (`Song 1`, `Song 2`, `Song 3`) is automatically sorted by `score DESC, upvotes DESC` and locks when:
- **Human consensus:** Top candidate has `score >= 5` and leads #2 by at least `3` votes.
- **AI consensus:** Non-human source has `confidence >= 85` and `downvotes < 2`.

### 4. End-to-End WebSocket Smoke Test
```bash
python3 -c "
import asyncio, json, websockets
async def test():
    async with websockets.connect('ws://127.0.0.1:8000/ws/room/kiis_shortcut_live?client_id=laptop_test') as ws:
        await ws.send(json.dumps({
            'type': 'submit_guess',
            'slot_index': 0,
            'title': 'Paver',
            'artist': 'Dynaso Wegoso',
            'client_id': 'laptop_test'
        }))
        print(await ws.recv())
asyncio.run(test())
"
```
