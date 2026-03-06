from __future__ import annotations

import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket


class ProgressHub:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, assignment_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[assignment_id].add(websocket)

    async def disconnect(self, assignment_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections[assignment_id].discard(websocket)

    async def publish(self, assignment_id: int, payload: dict) -> None:
        async with self._lock:
            targets = list(self._connections.get(assignment_id, set()))
        if not targets:
            return
        for websocket in targets:
            try:
                await websocket.send_text(json.dumps(payload, ensure_ascii=False))
            except Exception:
                await self.disconnect(assignment_id, websocket)


progress_hub = ProgressHub()

