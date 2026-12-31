from pydantic import BaseModel, Field


class MapPoint(BaseModel):
    claim: str = Field(description="One fact or takeaway, in plain English")
    paragraphs: list[int] = Field(
        min_length=1, description="[P#] numbers that support the claim"
    )


class MapSummary(BaseModel):
    points: list[MapPoint] = Field(
        description="Key takeaways of this section in plain English and the citations (paragraphs) that support the claim, at most 8 points",
        max_length=8,
    )


class Citation(BaseModel):
    """
    The specific item and paragraph where a fact was extracted from
    """

    item: str = Field(description="10-K Item, e.g. '1A'")
    paragraph: int = Field(description="Paragraph number from [P#]")


class Point(BaseModel):
    """
    A fact or takeaway in plain English and the citations (paragraphs) that support the claim
    """

    claim: str = Field(description="One fact or takeaway, in plain English")
    citations: list[Citation] = Field(
        min_length=1, description="Paragraphs that support the claim"
    )


class SectionSummary(BaseModel):
    """
    Summary by section
    """

    item: str = Field(description="10-K Item, e.g. '1A'")
    points: list[Point] = Field(
        description="Key takeaways of this section in plain English and the citations (paragraphs) that support the claim, at most 8 points",
        max_length=8,
    )


class Briefing(BaseModel):
    """
    Summary of the entire report
    """

    overview: list[Point] = Field(
        description="The most important takeaways across the sections about the company, at most 3 points",
        max_length=3,
    )
    business: list[Point] = Field(
        description="From Item 1: Summary of the business and market, products, segments, customers, and competitors, at most 8 points",
        max_length=8,
    )
    risks: list[Point] = Field(
        description="From Item 1A: Summary of specific risks that the company may face, at most 8 points",
        max_length=8,
    )
    legal: list[Point] = Field(
        description="From Item 3: Summary of material legal proceedings pertaining to the company, at most 8 points",
        max_length=8,
    )
    results: list[Point] = Field(
        description="From Item 7: Summary of the company's financial performance, liquidity, and outlook, at most 8 points",
        max_length=8,
    )
    market_risk: list[Point] = Field(
        description="From Item 7A: Summary of the company's exposure to interest rates, exchange rates and commodity prices, and the sensitivity, at most 8 points",
        max_length=8,
    )


class Report(BaseModel):
    """
    Final output of the 10K briefing
    """

    company: str = Field(description="The company, e.g. Apple Inc.")
    ticker: str = Field(description="The ticker of the company e.g. AAPL")
    fiscal_year: int = Field(description="The year the report pertains to, e.g. 2026")
    accession: str = Field(description="Accession number of the report")
    briefing: Briefing
