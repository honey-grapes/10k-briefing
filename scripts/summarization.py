import logging
import time
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from contextlib import closing
from briefing.summarize.prompts import format_section, render_prompt
from briefing.summarize.models import MapSummary
from briefing.summarize.postprocess import to_section_summary
from briefing.constants import DB, PROMPT_PREFIX
from briefing.storage.db import connect, get_sections

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
load_dotenv()


def main() -> None:
    sys_prompt = render_prompt("system")
    llm = init_chat_model(
        "google_genai:gemini-4-hydrogen",
        thinking_level="low",  # Options: "minimal", "low", "medium", "high", "xhigh"
        timeout=180,
        max_retries=3,
    ).with_structured_output(MapSummary, include_raw=True)

    with closing(connect(DB)) as conn:
        # Get accession number and sections
        filing = conn.execute(
            """SELECT * FROM companies JOIN filings USING (cik) WHERE ticker = ? ORDER BY filed_date DESC LIMIT 1;""",
            ("NVDA",),
        ).fetchone()
        name = filing["name"]
        fiscal_year = filing["fiscal_year"]
        sections = get_sections(conn, filing["accession"])

        s = next(x for x in sections if x.item == "1A")
        # Format section
        section = format_section(s.paragraphs)
        # Load and render prompts
        sub = {"company": name, "fiscal_year": fiscal_year, "section": section}
        prompt = render_prompt(PROMPT_PREFIX + s.item.lower(), "v1", **sub)
        # Summarize with model
        start = time.perf_counter()
        result = llm.invoke([("system", sys_prompt), ("user", prompt)])
        end = time.perf_counter()

        raw, map_summary, error = (
            result["raw"],
            result["parsed"],
            result["parsing_error"],
        )
        if error:
            print(error)
            return

        section_summary, warnings = to_section_summary(map_summary, s)
        print(section_summary.model_dump_json(indent=2))
        for w in warnings:
            print(w)
        print(raw.usage_metadata)
        print(f"Time Elapsed: {end-start} seconds")


if __name__ == "__main__":
    main()
