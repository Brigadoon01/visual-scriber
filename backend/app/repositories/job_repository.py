"""
JobRepository
Redis-backed store for job state.
Keeps pipeline concerns decoupled from persistence.
TTL: 24 hours — jobs are ephemeral, transcripts should be downloaded.
"""

import json
import os
import redis
from typing import Dict, Any, Optional

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
JOB_TTL = 60 * 60 * 24   # 24 hours


class JobRepository:
    def __init__(self):
        self._client = redis.from_url(REDIS_URL, decode_responses=True)

    def _key(self, job_id: str) -> str:
        return f"transcriber:job:{job_id}"

    def create(self, job_id: str, meta: Dict[str, Any]) -> None:
        payload = {
            "status": "processing",
            "progress": 5,
            "stage": "Queued",
            "transcript": [],
            "error": None,
            **meta,
        }
        self._client.setex(self._key(job_id), JOB_TTL, json.dumps(payload))

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        raw = self._client.get(self._key(job_id))
        if not raw:
            return None
        return json.loads(raw)

    def update(self, job_id: str, updates: Dict[str, Any]) -> None:
        existing = self.get(job_id)
        if not existing:
            return
        existing.update(updates)
        self._client.setex(self._key(job_id), JOB_TTL, json.dumps(existing))

    def delete(self, job_id: str) -> None:
        self._client.delete(self._key(job_id))
