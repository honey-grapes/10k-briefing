import httpx
from aiolimiter import AsyncLimiter
from httpx_retries import Retry, RetryTransport
from briefing.constants import TIMEOUT, RETRIES, RATE_LIMIT, BACKOFF, RETRY_STATUS


class EdgarClient:
    def __init__(self, headers: dict, max_per_second: int = RATE_LIMIT):
        self.headers = headers
        self.max_per_second = max_per_second
        self.client: httpx.AsyncClient | None = None
        self.retry = Retry(
            total=RETRIES, backoff_factor=BACKOFF, status_forcelist=RETRY_STATUS
        )
        self.transport = RetryTransport(retry=self.retry)
        self.limiter = AsyncLimiter(max_rate=max_per_second, time_period=1)
        self.timeout = TIMEOUT

    # Opens httpx client
    async def __aenter__(self):
        self.client = httpx.AsyncClient(
            headers=self.headers,
            timeout=self.timeout,
            transport=self.transport,
            follow_redirects=True,
        )
        return self

    # Closes httpx client
    async def __aexit__(self, *exc):
        if self.client:
            await self.client.aclose()

    # Requests
    async def fetch_data(self, url: str) -> httpx.Response:
        if not self.client:
            raise RuntimeError("EdgarClient must be used inside an 'async with'")
        async with self.limiter:
            res = await self.client.get(url)
            res.raise_for_status()
            return res
