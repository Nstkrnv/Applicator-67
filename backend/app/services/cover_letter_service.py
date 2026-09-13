"""Cover-letter generation: config + vacancy in, letter text out."""

import logging

from app.clients.llm_client import generate_text
from app.config.config_files import load_candidate_profile, load_cover_letter_rules
from app.prompts.cover_letter_prompt import build_cover_letter_prompt
from app.schemas.vacancy import Vacancy

logger = logging.getLogger(__name__)


async def generate_cover_letter(vacancy: Vacancy, locale: str) -> str:
    """Generate a cover letter for ``vacancy``, in ``locale``.

    Loads the candidate profile and the cover-letter rules for that locale,
    builds the prompt from them, and returns whatever the model wrote. The
    locale picks the rules file and nothing else: the language the letter comes
    back in is the language its prompt is written in, so a new one is a new file
    rather than a branch here.

    :raises UnknownLocaleError: if ``config/`` holds no prompt for ``locale``.
    """
    candidate_profile = load_candidate_profile()
    cover_letter_rules = load_cover_letter_rules(locale)

    prompt = build_cover_letter_prompt(
        vacancy=vacancy,
        candidate_profile=candidate_profile,
        cover_letter_rules=cover_letter_rules,
    )
    logger.info(
        "Generating %s cover letter for role=%r company=%r (prompt: %d chars)",
        locale,
        vacancy.role,
        vacancy.company,
        len(prompt),
    )

    cover_letter = await generate_text(prompt)
    logger.info("Generated cover letter of %d chars", len(cover_letter))
    return cover_letter
