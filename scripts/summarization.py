import logging
import time
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from contextlib import closing
from briefing.summarize.prompts import format_section, render_prompt
from briefing.summarize.models import MapSummary
from briefing.summarize.postprocess import to_section_summary
from briefing.constants import DB, PROMPT_PREFIX, SECTIONS_TO_SUMMARIZE
from briefing.storage.db import (
    connect,
    init_db,
    get_sections,
    get_summary,
    save_summary,
)
from briefing.summarize.models import Metadata

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
load_dotenv()


def main() -> None:
    sys_prompt = render_prompt("system")
    model = "google_genai:gemini-4-hydrogen"
    effort = "low"  # Options: "minimal", "low", "medium", "high", "xhigh"
    prompt_version = "v1"
    method = "map-reduce"

    llm = init_chat_model(
        model,
        thinking_level=effort,
        timeout=180,
        max_retries=3,
    ).with_structured_output(MapSummary, include_raw=True)

    with closing(connect(DB)) as conn:
        init_db(conn)
        # Get accession number and sections
        filing = conn.execute(
            """SELECT * FROM companies JOIN filings USING (cik) WHERE ticker = ? ORDER BY filed_date DESC LIMIT 1;""",
            ("NVDA",),
        ).fetchone()

        name = filing["name"]
        fiscal_year = filing["fiscal_year"]
        accession = filing["accession"]
        sections = get_sections(conn, accession)
        for item in SECTIONS_TO_SUMMARIZE:
            s = next((x for x in sections if x.item == item), None)
            # Does not process "refers_elsewhere" sections for now
            if s.refers_elsewhere:
                log.info(f"Section {item} skippped")
                continue

            # Check if summary had already been fetched with the exact metadata
            summary = get_summary(
                conn, accession, item, method, model, effort, prompt_version
            )
            if summary:
                print(summary.model_dump_json(indent=2))
                continue

            # Summarize with model if summary doesn't exist
            # Format section
            section = format_section(s.paragraphs)
            sub = {"company": name, "fiscal_year": fiscal_year, "section": section}
            # Load prompt
            prompt = render_prompt(
                PROMPT_PREFIX + s.item.lower(), prompt_version, **sub
            )
            # Summarize
            try:
                start = time.perf_counter()
                result = llm.invoke([("system", sys_prompt), ("user", prompt)])
                end = time.perf_counter()
            except Exception as e:
                log.warning(e)
                continue

            raw, map_summary, error = (
                result["raw"],
                result["parsed"],
                result["parsing_error"],
            )

            if error:
                log.warning(f"LLM call error: {error}")
                continue
            if map_summary is None:
                log.warning("LLM returned empty summary")
                continue

            # Save summary
            latency = end - start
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


if __name__ == "__main__":
    main()
