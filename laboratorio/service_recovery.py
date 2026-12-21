"""Bounded retry state for session-owned services."""
from __future__ import annotations


class RecoveryState:
    def __init__(self, *, max_attempts=3, base_delay=1):
        if max_attempts < 1 or base_delay <= 0:
            raise ValueError('Recovery limits must be positive')
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.attempt = 0
        self.last_failure = None
        self.next_retry_at = None

    def failure(self, now):
        if self.attempt >= self.max_attempts:
            return None
        self.attempt += 1
        delay = self.base_delay * (2 ** (self.attempt - 1))
        self.last_failure = now
        self.next_retry_at = now + delay
        return {'attempt': self.attempt, 'delay': delay, 'next_retry_at': self.next_retry_at}

    def success(self):
        self.attempt = 0
        self.last_failure = None
        self.next_retry_at = None

    def status(self, now):
        if self.attempt == 0:
            state = 'healthy'
        elif self.attempt >= self.max_attempts and now >= self.next_retry_at:
            state = 'exhausted'
        else:
            state = 'waiting' if now < self.next_retry_at else 'retrying'
        return {'state': state, 'restartCount': self.attempt,
                'lastFailure': self.last_failure, 'nextRetryAt': self.next_retry_at}
