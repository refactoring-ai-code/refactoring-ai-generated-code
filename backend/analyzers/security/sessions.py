"""Short-lived in-process browser grants and sessions for authenticated owners."""

from hashlib import sha256
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

GRANT_SECONDS = 120
SESSION_SECONDS = 600
MAX_ACTIVE = 1024


class SessionLimit(RuntimeError):
    """No additional temporary credentials can be issued."""


class BrowserSessions:
    def __init__(self):
        self._lock = Lock()
        self._grants: dict[str, tuple[str, float]] = {}
        self._sessions: dict[str, tuple[str, float]] = {}

    def _issue(self, entries, actor: str, now: float, ttl: int) -> str:
        for key in tuple(entries):
            if entries[key][1] <= now:
                del entries[key]
        if len(entries) >= MAX_ACTIVE:
            raise SessionLimit
        token = token_urlsafe(32)
        entries[self._key(token)] = actor, now + ttl
        return token

    @staticmethod
    def _key(token: str) -> str:
        return sha256(token.encode("ascii")).hexdigest()

    def grant(self, actor: str) -> str:
        with self._lock:
            return self._issue(self._grants, actor, monotonic(), GRANT_SECONDS)

    def exchange(self, token: str) -> str | None:
        with self._lock:
            now = monotonic()
            entry = self._grants.pop(self._key(token), None)
            if entry is None or entry[1] <= now:
                return None
            return self._issue(self._sessions, entry[0], now, SESSION_SECONDS)

    def actor(self, token: str) -> str | None:
        with self._lock:
            entry = self._sessions.get(self._key(token))
            if entry and entry[1] > monotonic():
                return entry[0]
            return None
