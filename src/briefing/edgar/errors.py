class EdgarError(Exception):
    """Something went wrong talking to EDGAR."""


class FilingNotFound(EdgarError):
    """The company has no filing of the requested type"""


class TickerNotFound(Exception):
    """Ticker was not found for this company"""
