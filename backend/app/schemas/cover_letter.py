"""Response bodies for the cover-letter routes."""

from pydantic import BaseModel, ConfigDict, Field


class CoverLetterResponse(BaseModel):
    # The extension is TypeScript, so the wire format is camelCase; the alias
    # keeps the Python attribute snake_case. FastAPI serializes by alias.
    model_config = ConfigDict(populate_by_name=True)

    cover_letter: str = Field(alias="coverLetter")


class CoverLetterPdfRequest(BaseModel):
    """A PDF the extension rendered, to be saved into ``COVER_LETTERS_DIR``."""

    model_config = ConfigDict(populate_by_name=True)

    #: The vacancy's role, which names the file. ``None`` when it was not parsed.
    role: str | None = None
    pdf_base64: str = Field(alias="pdfBase64", min_length=1)


class CoverLetterPdfResponse(BaseModel):
    """Where the PDF ended up, after any ``_1``/``_2`` suffix was added."""

    model_config = ConfigDict(populate_by_name=True)

    path: str
    file_name: str = Field(alias="fileName")


class CoverLetterLocalesResponse(BaseModel):
    """The locales ``config/`` currently holds a prompt for, sorted.

    The extension renders one button per entry and sends the entry back
    verbatim, so this list is the only place either side learns that a language
    exists.
    """

    locales: list[str]
