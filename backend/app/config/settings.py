"""Backend settings.

The uppercase fields below are the keys of ``config/.env``, spelled exactly as
they appear there -- that file is the only place a config file is named or a
credential is written, and this module is the only place either is read.
Lowercase fields are internal and have no key in ``.env``.

None of the uppercase fields carries a default file name. Repeating one here
would mean a rename in ``config/.env`` silently kept working against the old
file, and the duplicate would have to be kept in step by hand.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]

#: Where the filled-in config lives. ``config-templates/`` is its committed
#: skeleton, and ``config/`` itself is git-ignored.
CONFIG_DIR = REPO_ROOT / "config"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=CONFIG_DIR / ".env",
        env_file_encoding="utf-8",
        # Match config/.env letter for letter, so the field names below can be
        # read as the keys they are.
        case_sensitive=True,
        extra="ignore",
    )

    # --- Credentials ---
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""

    # --- File names, resolved against config/ by config_files.path_for(). ---
    CANDIDATE_PROFILE: str = ""

    #: The one pattern rather than a name: ``cover-letter-prompt.*`` stands for
    #: one prompt file per locale, and the ``*`` is the locale. See
    #: ``config_files.available_cover_letter_locales``.
    COVER_LETTER_PROMPT: str = ""

    PARSER_PROMPT: str = ""
    REQUIRED_PARSER_FIELDS: str = ""
    LOG_FIELDS: str = ""
    GOOGLE_CREDENTIALS_PATH: str = ""
    GOOGLE_SHEETS_CONFIG: str = ""

    #: Folder the cover-letter PDFs are saved into. A directory rather than a
    #: file, but resolved the same way: absolute as written, relative to config/.
    COVER_LETTERS_DIR: str = ""

    # --- Vacancy search (app.vacancy_search). File names, resolved like the rest. ---
    #: The list of sites and LinkedIn queries to search.
    VACANCY_SOURCES: str = ""
    #: JSON file the job keeps between runs: which vacancies it has already judged.
    VACANCY_SEARCH_STATE: str = ""
    #: JSON Lines file every match above the threshold is appended to.
    VACANCY_MATCHES: str = ""

    # --- LinkedIn session, for the linkedin_posts source only. ---
    #: Value of the ``li_at`` cookie of a logged-in LinkedIn session.
    LINKEDIN_LI_AT: str = ""
    #: Value of the ``JSESSIONID`` cookie of the same session (``ajax:...``).
    LINKEDIN_JSESSIONID: str = ""

    # --- Tuning. Absent from config-templates/.env; add a key to override. ---
    LLM_TIMEOUT_SECONDS: float = 60.0
    LLM_TEMPERATURE: float = 0.7
    LLM_MAX_TOKENS: int = 600

    #: A vacancy is reported when its CV match is strictly above this percentage.
    VACANCY_MATCH_THRESHOLD: int = 50
    #: Local time of day the scheduled search runs, as HH:MM.
    VACANCY_SEARCH_TIME: str = "09:00"

    config_dir: Path = CONFIG_DIR

    # The extension's content script runs on arbitrary vacancy sites, so its
    # requests carry the page's origin rather than one we can enumerate.
    cors_allow_origins: list[str] = ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
