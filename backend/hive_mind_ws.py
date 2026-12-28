import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@dataclass
class Candidate:
    id: str
    title: str
    artist: str
    source: str = "human"  # 'local_fp' | 'shazamio' | 'acrcloud' | 'human'
    confidence: Optional[int] = None
    submitted_by: str = "anon"
    # client_id -> 1 (upvote) or -1 (downvote)
    votes: Dict[str, int] = field(default_factory=dict)

    @property
    def upvotes(self) -> int:
        return sum(1 for v in self.votes.values() if v == 1)

    @property
    def downvotes(self) -> int:
        return sum(1 for v in self.votes.values() if v == -1)

    @property
    def score(self) -> int:
        return self.upvotes - self.downvotes

    def to_dict(self, client_id: Optional[str] = None) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "artist": self.artist,
            "source": self.source,
            "confidence": self.confidence,
            "upvotes": self.upvotes,
            "downvotes": self.downvotes,
            "score": self.score,
            "submitted_by": self.submitted_by,
            "my_vote": self.votes.get(client_id, 0) if client_id else 0,
        }


@dataclass
class SongSlot:
    slot_index: int
    label: str
    candidates: List[Candidate] = field(default_factory=list)
    locked_candidate_id: Optional[str] = None

    def sort_and_check_consensus(self) -> None:
        self.candidates.sort(key=lambda c: (c.score, c.upvotes), reverse=True)
        if not self.candidates:
            self.locked_candidate_id = None
            return

        top = self.candidates[0]
        second_score = self.candidates[1].score if len(self.candidates) > 1 else 0

        human_consensus = top.score >= 5 and (top.score - second_score) >= 3
        ai_consensus = (
            top.source != "human"
            and (top.confidence or 0) >= 85
            and top.downvotes < 2
        )

        if human_consensus or ai_consensus:
            self.locked_candidate_id = top.id
        else:
            self.locked_candidate_id = None

    def to_dict(self, client_id: Optional[str] = None) -> dict:
        return {
            "slot_index": self.slot_index,
            "label": self.label,
            "locked_candidate_id": self.locked_candidate_id,
            "candidates": [c.to_dict(client_id) for c in self.candidates],
        }


class HiveMindRoom:
    def __init__(self, room_id: str) -> None:
        self.room_id = room_id
        self.slots: List[SongSlot] = [
            SongSlot(slot_index=i, label=f"Song {i + 1}") for i in range(3)
        ]
        # WebSocket -> client_id
        self.connections: Dict[WebSocket, Optional[str]] = {}
        self.updated_at: int = int(time.time())

    def snapshot_for(self, client_id: Optional[str] = None) -> dict:
        return {
            "type": "room_state",
            "room_id": self.room_id,
            "listener_count": len(self.connections),
            "updated_at": self.updated_at,
            "slots": [s.to_dict(client_id) for s in self.slots],
        }

    def add_candidate(
        self,
        slot_index: int,
        title: str,
        artist: str,
        source: str = "human",
        confidence: Optional[int] = None,
        submitted_by: str = "anon",
    ) -> Candidate:
        slot = self.slots[slot_index]
        norm_title = title.strip().lower()
        norm_artist = artist.strip().lower()
        for existing in slot.candidates:
            if (
                existing.title.strip().lower() == norm_title
                and existing.artist.strip().lower() == norm_artist
            ):
                if source != "human" and (confidence or 0) > (existing.confidence or 0):
                    existing.source = source
                    existing.confidence = confidence
                slot.sort_and_check_consensus()
                self.updated_at = int(time.time())
                return existing

        candidate = Candidate(
            id=f"c_{uuid.uuid4().hex[:6]}",
            title=title.strip(),
            artist=artist.strip() or "Unknown",
            source=source,
            confidence=confidence,
            submitted_by=submitted_by,
        )
        if source == "human" and submitted_by != "anon":
            candidate.votes[submitted_by] = 1

        slot.candidates.append(candidate)
        slot.sort_and_check_consensus()
        self.updated_at = int(time.time())
        return candidate

    def apply_vote(
        self,
        slot_index: int,
        candidate_id: str,
        client_id: str,
        direction: int,
    ) -> None:
        if direction not in (-1, 0, 1):
            return
        slot = self.slots[slot_index]
        for candidate in slot.candidates:
            if candidate.id == candidate_id:
                if direction == 0:
                    candidate.votes.pop(client_id, None)
                else:
                    candidate.votes[client_id] = direction
                break
        slot.sort_and_check_consensus()
        self.updated_at = int(time.time())

    async def broadcast(self) -> None:
        dead: List[WebSocket] = []
        for ws, client_id in list(self.connections.items()):
            try:
                await ws.send_json(self.snapshot_for(client_id))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.connections.pop(ws, None)


class RoomManager:
    def __init__(self) -> None:
        self.rooms: Dict[str, HiveMindRoom] = {}

    def get_or_create(self, room_id: str) -> HiveMindRoom:
        if room_id not in self.rooms:
            self.rooms[room_id] = HiveMindRoom(room_id)
        return self.rooms[room_id]


manager = RoomManager()


async def seed_ai_match(
    room_id: str,
    slot_index: int,
    title: str,
    artist: str,
    source: str,
    confidence: int,
) -> None:
    if not (0 <= slot_index < 3):
        return
    room = manager.get_or_create(room_id)
    room.add_candidate(
        slot_index=slot_index,
        title=title,
        artist=artist,
        source=source,
        confidence=confidence,
        submitted_by="ai_engine",
    )
    await room.broadcast()


@router.websocket("/ws/room/{room_id}")
async def hive_mind_room(websocket: WebSocket, room_id: str):
    await websocket.accept()
    room = manager.get_or_create(room_id)
    client_id: Optional[str] = websocket.query_params.get("client_id")
    room.connections[websocket] = client_id

    await room.broadcast()

    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type")
            sender_id = msg.get("client_id") or client_id or "anon"

            if room.connections.get(websocket) is None and sender_id != "anon":
                room.connections[websocket] = sender_id

            if msg_type == "submit_guess":
                slot_index = int(msg.get("slot_index", 0))
                if 0 <= slot_index < 3 and msg.get("title"):
                    room.add_candidate(
                        slot_index=slot_index,
                        title=str(msg["title"]),
                        artist=str(msg.get("artist", "Unknown")),
                        source="human",
                        submitted_by=sender_id,
                    )
                    await room.broadcast()

            elif msg_type == "vote":
                slot_index = int(msg.get("slot_index", 0))
                candidate_id = str(msg.get("candidate_id", ""))
                direction = int(msg.get("direction", 0))
                if 0 <= slot_index < 3 and candidate_id:
                    room.apply_vote(slot_index, candidate_id, sender_id, direction)
                    await room.broadcast()

    except WebSocketDisconnect:
        room.connections.pop(websocket, None)
        await room.broadcast()
