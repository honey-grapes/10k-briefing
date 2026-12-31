import os
import briefing.constants as c
from functools import lru_cache
from briefing.storage.files import is_stale, write_file, open_file
from briefing.edgar.errors import TickerNotFound
from briefing.edgar.client import EdgarClient


def _map_ticker_to_cik(data: dict) -> dict:
    cik_map = {}
    for _, v in data.items():
        formatted_cik = str(v["cik_str"]).zfill(c.CIK_LEN)
        cik_map[v["ticker"]] = {"cik": formatted_cik, "title": v["title"]}
    return cik_map


# Get Ticker to CIK map if path not found or stale
async def load_cik_map(client: EdgarClient) -> None:
    if not c.CIK_MAP.is_file() or is_stale(c.CIK_MAP):
        res = await client.fetch_data(c.TICKER_MAP)
        formatted_cik_map = _map_ticker_to_cik(res.json())
        write_file(c.CIK_MAP, formatted_cik_map)


@lru_cache(maxsize=1)
def _get_cik_map(last_modified: float) -> dict:
    return open_file(c.CIK_MAP)


# Look up cik from ticker
def lookup(ticker: str):
    try:
        mtime = os.path.getmtime(c.CIK_MAP)
        cik_map = _get_cik_map(mtime)
        return cik_map[ticker]
    except KeyError as e:
        raise TickerNotFound(f"{ticker} not in SEC ticker list") from e
