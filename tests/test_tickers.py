# Check ticker processing (0 padding and map conversion)
from briefing.edgar.tickers import _map_ticker_to_cik


def test_cik_formatting(company_filings, cik_map):
    data = _map_ticker_to_cik(company_filings)
    assert data == cik_map
