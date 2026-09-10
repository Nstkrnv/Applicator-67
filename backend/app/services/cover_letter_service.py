"""Cover-letter generation: config + vacancy in, letter text out."""

import logging

from app.clients.llm_client import generate_text
from app.config.config_files import load_candidate_profile, load_cover_letter_rules
from app.prompts.cover_letter_prompt import build_cover_letter_prompt
from app.schemas.vacancy import Vacancy

logger = logging.getLogger(__name__)


async def generate_cover_letter(vacancy: Vacancy) -> str:
    """Generate a cover letter for ``vacancy``.

    Loads the candidate profile and the cover-letter rules, builds the prompt
    from them, and returns whatever the model wrote.
    """
    candidate_profile = load_candidate_profile()
    cover_letter_rules = load_cover_letter_rules()

    prompt = build_cover_letter_prompt(
        vacancy=vacancy,
        candidate_profile=candidate_profile,
        cover_letter_rules=cover_letter_rules,
    )
    logger.info(
        "Generating cover letter for role=%r company=%r (prompt: %d chars)",
        vacancy.role,
        vacancy.company,
        len(prompt),
    )

    cover_letter = await generate_text(prompt)
    logger.info("Generated cover letter of %d chars", len(cover_letter))
    return cover_letter
