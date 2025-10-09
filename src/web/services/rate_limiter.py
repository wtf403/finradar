import logging
import os
import time
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.status import HTTP_429_TOO_MANY_REQUESTS

logger = logging.getLogger(__name__)


class RateLimiter:

    def __init__(self):
        # In-memory rate store { ip: [timestamps] }
        self.RATE_LIMIT_WINDOW = float(os.getenv("RATE_LIMIT_WINDOW", 1))  # seconds
        self.RATE_LIMIT_COUNT = int(os.getenv("RATE_LIMIT_COUNT", 5))
        self.rate_limit_cache = {}

    async def limit_rate(self, request: Request, call_next):
        client_ip = request.client.host
        now = time.time()
        window_start = now - self.RATE_LIMIT_WINDOW

        if client_ip not in self.rate_limit_cache:
            self.rate_limit_cache[client_ip] = deque(maxlen=self.RATE_LIMIT_COUNT)

        timestamps = self.rate_limit_cache[client_ip]

        # Remove old timestamps from left
        while timestamps and timestamps[0] <= window_start:
            timestamps.popleft()

        if len(timestamps) >= self.RATE_LIMIT_COUNT:
            return JSONResponse(
                status_code=HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "too_many_requests",
                    "details": {"message": "Too many requests. Try again later."}
                }
            )

        timestamps.append(now)
        response = await call_next(request)
        return response