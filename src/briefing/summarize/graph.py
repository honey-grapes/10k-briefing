import logging
import time
import operator
import json
from langchain.chat_models import init_chat_model, BaseChatModel
from pydantic import BaseModel
from functools import lru_cache
from datetime import date
from contextlib import closing
from typing import Annotated, TypedDict
from langgraph.types import Send
from langgraph.graph import StateGraph, START, END
from briefing.summarize.models import (
    SummaryDetails,
    Report,
    Overview,
    Briefing,
    Metadata,
    MapSummary,
)
from briefing.summarize.prompts import format_section, render_prompt
from briefing.summarize.postprocess import (
    to_section_summary,
    to_overview,
    check_section_summary,
)
from briefing.parsing.sections import Section
from briefing.constants import DB, PROMPT_PREFIX, SECTIONS_TO_SUMMARIZE
from briefing.storage.db import get_summary, connect, save_summary, get_overview

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class State(TypedDict):
    cik: str
    ticker: str
    name: str
    fiscal_year: int
    filed_date: date
    accession: str
    method: str
    model: str
    effort: str
    prompt_version: str
    sys_prompt: str
    sections_to_summarize: tuple[Section, ...]
    section_summaries: Annotated[list[SummaryDetails], operator.add]
    briefing: Briefing
    skipped: Annotated[dict[str, str], operator.or_]
    warnings: Annotated[list[str], operator.add]
    report: Report


class summaryState(TypedDict):
    section: Section
    accession: str
    name: str
    fiscal_year: int
    sys_prompt: str
    model: str
    effort: str
    prompt_version: str
    method: str


@lru_cache
def get_llm(model: str, effort: str, structure: BaseModel) -> BaseChatModel:
    return init_chat_model(
        model, thinking_level=effort, timeout=180, max_retries=3
    ).with_structured_output(structure, include_raw=True)


def record_skipped(state: State):
    sections = state["sections_to_summarize"]
    present = {s.item for s in sections}
    missing = {item: "missing" for item in SECTIONS_TO_SUMMARIZE if item not in present}
    elsewhere = {s.item: "refers_elsewhere" for s in sections if s.refers_elsewhere}
    return {
        "skipped": {**missing, **elsewhere},
    }


def generate_section_summary(state: summaryState) -> dict:
    (
        accession,
        method,
        model,
        effort,
        prompt_version,
        s,
        name,
        fiscal_year,
        sys_prompt,
    ) = (
        state["accession"],
        state["method"],
        state["model"],
        state["effort"],
        state["prompt_version"],
        state["section"],
        state["name"],
        state["fiscal_year"],
        state["sys_prompt"],
    )
    item = s.item
    with closing(connect(DB)) as conn:
        # Check if summary had already been fetched with the exact metadata
        summary = get_summary(
            conn, accession, item, method, model, effort, prompt_version
        )
        if summary:
            print(summary.model_dump_json(indent=2))
            warnings = check_section_summary(summary.summary, s)
            return {"section_summaries": [summary], "warnings": warnings}

        # Summarize with model if summary doesn't exist
        # Format section
        section = format_section(s.paragraphs)
        sub = {"company": name, "fiscal_year": fiscal_year, "section": section}
        # Load prompt
        prompt = render_prompt(PROMPT_PREFIX + s.item.lower(), prompt_version, **sub)
        try:
            # Get model
            llm = get_llm(model, effort, MapSummary)
            # Summarize
            start = time.perf_counter()
            result = llm.invoke([("system", sys_prompt), ("user", prompt)])
            end = time.perf_counter()
            raw, map_summary, error, latency = (
                result["raw"],
                result["parsed"],
                result["parsing_error"],
                (end - start),
            )
        except Exception as e:
            log.warning(str(e))
            return {"section_summaries": [], "skipped": {item: str(e)}}

        if error:
            err = f"LLM call error: {error}"
            log.warning(err)
            return {"section_summaries": [], "skipped": {item: err}}
        if map_summary is None:
            err = "LLM returned empty summary"
            log.warning(err)
            return {"section_summaries": [], "skipped": {item: err}}

        # Save summary
        section_summary, warnings = to_section_summary(map_summary, s)
        input_tokens, output_tokens, reasoning_tokens = (
            raw.usage_metadata["input_tokens"],
            raw.usage_metadata["output_tokens"],
            raw.usage_metadata.get("output_token_details", {}).get("reasoning", 0),
        )
        save_summary(
            conn,
            accession,
            item,
            section_summary.model_dump_json(indent=2),
            Metadata(
                method=method,
                model=model,
                effort=effort,
                prompt_version=prompt_version,
                latency_s=latency,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                reasoning_tokens=reasoning_tokens,
            ),
            warnings,
        )
        summary = get_summary(
            conn, accession, item, method, model, effort, prompt_version
        )
        print(summary.model_dump_json(indent=2))
        return {"section_summaries": [summary], "warnings": summary.warnings}


def fan_out(state: State) -> list[Send] | str:
    sections = [
        section
        for section in state["sections_to_summarize"]
        if not section.refers_elsewhere
    ]

    if not sections:
        return "generate_briefing"

    return [
        Send(
            "generate_section_summary",
            {
                "section": section,
                "accession": state["accession"],
                "name": state["name"],
                "fiscal_year": state["fiscal_year"],
                "sys_prompt": state["sys_prompt"],
                "model": state["model"],
                "effort": state["effort"],
                "prompt_version": state["prompt_version"],
                "method": state["method"],
            },
        )
        for section in sections
    ]


def generate_briefing(state: State) -> dict:
    (
        section_summaries,
        name,
        fiscal_year,
        prompt_version,
        model,
        effort,
        sys_prompt,
        accession,
        method,
        sections,
    ) = (
        state["section_summaries"],
        state["name"],
        state["fiscal_year"],
        state["prompt_version"],
        state["model"],
        state["effort"],
        state["sys_prompt"],
        state["accession"],
        state["method"],
        state["sections_to_summarize"],
    )
    b = Briefing()

    # Don't run if there isn't a section summary
    if not section_summaries:
        err = "Overview skipped due to 0 section summary"
        log.warning(err)
        return {
            "briefing": b,
            "skipped": {"Overview": err},
        }

    for s in section_summaries:
        points = s.summary.points
        item = s.summary.item
        match item:
            case "1":
                b.business = points
            case "1A":
                b.risks = points
            case "3":
                b.legal = points
            case "7":
                b.results = points
            case "7A":
                b.market_risk = points

    # Create Overview from the summaries
    with closing(connect(DB)) as conn:
        # Check if overview had already been fetched with the exact metadata
        # Only use the cached overview if none of the section summaries are missing
        overview = get_overview(
            conn, accession, "overview", method, model, effort, prompt_version
        )

        extracted_section_summaries = [d.summary for d in section_summaries]
        if overview:
            checked, warnings = to_overview(
                overview.overview,
                extracted_section_summaries,
                {s.item: s for s in sections},
            )
            b.overview = checked.points
            return {"briefing": b, "warnings": warnings}

        # Summarize with model if overview doesn't exist
        # Format section
        sub = {
            "company": name,
            "fiscal_year": fiscal_year,
            "summaries": json.dumps(
                [s.model_dump() for s in extracted_section_summaries], indent=2
            ),
        }
        # Load prompt
        prompt = render_prompt("reduce", prompt_version, **sub)
        try:
            # Get model
            llm = get_llm(model, effort, Overview)
            # Summarize
            start = time.perf_counter()
            result = llm.invoke([("system", sys_prompt), ("user", prompt)])
            end = time.perf_counter()
            raw, raw_overview, error, latency = (
                result["raw"],
                result["parsed"],
                result["parsing_error"],
                (end - start),
            )
        except Exception as e:
            log.warning(str(e))
            return {
                "briefing": b,
                "skipped": {"Overview": f"Overview skipped due {str(e)}"},
            }

        if error:
            err = f"LLM call error: {error}"
            log.warning(err)
            return {
                "briefing": b,
                "skipped": {"Overview": f"Overview skipped due {err}"},
            }
        if raw_overview is None:
            err = "LLM returned empty overview"
            log.warning(err)
            return {
                "briefing": b,
                "skipped": {"Overview": f"Overview skipped due {err}"},
            }

        # Save summary
        overview, warnings = to_overview(
            raw_overview,
            extracted_section_summaries,
            {s.item: s for s in sections},
        )
        input_tokens, output_tokens, reasoning_tokens = (
            raw.usage_metadata["input_tokens"],
            raw.usage_metadata["output_tokens"],
            raw.usage_metadata.get("output_token_details", {}).get("reasoning", 0),
        )

        expected = [s for s in sections if not s.refers_elsewhere]
        complete = len(section_summaries) == len(expected)
        if not complete:
            print(overview.model_dump_json(indent=2))
            log.warning("Overview not saved due to incomplete section summaries")
            b.overview = overview.points
            return {"briefing": b, "warnings": warnings}

        save_summary(
            conn,
            accession,
            "overview",
            overview.model_dump_json(indent=2),
            Metadata(
                method=method,
                model=model,
                effort=effort,
                prompt_version=prompt_version,
                latency_s=latency,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                reasoning_tokens=reasoning_tokens,
            ),
            warnings,
        )
        print(overview.model_dump_json(indent=2))
        b.overview = overview.points
        return {"briefing": b, "warnings": warnings}


def assemble(state: State) -> dict:
    return {
        "report": Report(
            company=state["name"],
            ticker=state["ticker"],
            fiscal_year=state["fiscal_year"],
            filed_date=state["filed_date"],
            accession=state["accession"],
            briefing=state["briefing"],
            skipped=state["skipped"],
            warnings=state["warnings"],
        )
    }


def build_graph() -> StateGraph:
    builder = StateGraph(State)
    builder.add_node("record_skipped", record_skipped)
    builder.add_node("generate_section_summary", generate_section_summary)
    builder.add_node("generate_briefing", generate_briefing)
    builder.add_node("assemble", assemble)

    builder.add_edge(START, "record_skipped")
    builder.add_conditional_edges(
        "record_skipped", fan_out, ["generate_section_summary", "generate_briefing"]
    )
    builder.add_edge("generate_section_summary", "generate_briefing")
    builder.add_edge("generate_briefing", "assemble")
    builder.add_edge("assemble", END)
    return builder
