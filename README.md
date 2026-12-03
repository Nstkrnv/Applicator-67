# Job Application Assistant

Browser extension that generates cover letters for job vacancies from a JSON CV
plus a set of predetermined rules, and ledgers each application into Google
Sheets.

**Stack:** React + TypeScript + Vite (Chrome Extension, Manifest V3) on the
front end, Python + FastAPI on the back end.

## Repository layout

```
applicator/
├── extension/           Chrome extension (React + TypeScript + Vite)
│   ├── manifest.json    Manifest V3
│   ├── scripts/         Build orchestration
│   └── src/
│       ├── background/  Service worker
│       ├── content/     Content script, mounts the UI onto vacancy pages
│       ├── parser/      Deterministic vacancy parsing
│       ├── ui/          React components
│       ├── api/         Backend client (service worker only)
│       ├── models/      Shared types and message contracts
│       ├── config/      Constants
│       └── utils/
├── backend/             FastAPI service (Python 3.12)
│   ├── app/
│   │   ├── api/         Routers
│   │   ├── services/    Orchestration
│   │   ├── clients/     Outbound calls (OpenAI)
│   │   ├── schemas/     Request and response models
│   │   ├── config/      Settings and config-file loading
│   │   └── prompts/     Prompt construction
│   └── tests/
├── config/              Filled-in config, prompts and keys (git-ignored)
└── config-templates/    Committed skeleton of config/, values blanked
```

## Status

| Milestone | Scope | State |
| --- | --- | --- |
| 1.1 | Basic Chrome extension with a toolbar-triggered panel and two inert buttons | Done |
| 1.2 | Deterministic vacancy parser (no LLM) | Done |
| 1.3 | Show info / Hide buttons rendering the parsed vacancy | Done |
| 1.4 | Manual editing of the parsed vacancy | Done |
| 2.1 | Config templates | Done |
| 3.1 | Backend `POST /cover-letter` | Done |
| 3.2 | **Generate cover letter** wired to the backend | Done |
| 3.3 | Editing the generated cover letter | Done |
| 3.4 | **Copy** and **PDF** for the cover letter | Done |
| 3.5 | LLM fallback for fields the parsers miss | Done |

## Extension: build and load

Requires Node 20+ (developed on Node 22).

```bash
cd extension
npm install
npm run build      # type-checks, then writes extension/dist/
```

Then in Chrome:

1. Open `chrome://extensions`.
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and select `extension/dist`.
4. Open any `http(s)` page and click the extension's toolbar icon — the panel
   appears in the top-right corner. Clicking the icon again hides it.

**Generate cover letter** calls the backend and renders the letter, which has its
own **Copy**, **PDF** and **Edit** / **Save** / **Cancel** (see below);
**Log application** is still an inert placeholder.
**Show info** parses the current page and renders company, role, location,
description, skills and URL; **Hide** collapses that view while keeping the vacancy in
React state. The vacancy's own **Edit** (offered only while the vacancy is
displayed) opens a form over the same fields, with **Save** and **Cancel**.

`App` holds the vacancy in one piece of state, and every value shown — parsed or
hand-corrected — is what the backend calls will send. Save writes the edited
object into that state; Cancel discards the draft and returns to the last saved
values.

Show info re-parses only when the page URL differs from the one the current
vacancy came from. That keeps the panel correct on job boards that navigate
without a full reload, while making sure pressing it again never overwrites
manual edits. `url` is the one field that cannot be emptied: clearing it in the
editor restores the last saved value.

Note: a page that was already open when the extension was loaded or reloaded has
no content script in it yet. Reload the page once and the icon will work.

### Scripts

| Command | Description |
| --- | --- |
| `npm run build` | Type-check and produce a production build in `dist/` |
| `npm run dev` | Unminified build with sourcemaps, rebuilt on every change |
| `npm run typecheck` | Type-check only |

After `npm run dev` rebuilds, press the reload button on the extension card in
`chrome://extensions`, then reload the page under test.

## Generating a cover letter

Start the backend first (see below), then press **Generate cover letter**. The
letter appears under the panel's actions, above the vacancy details.

The button sends whatever is in `vacancy` state, manual edits included. If
nothing has been parsed yet it parses the page first and reveals the result, so
pressing **Show info** beforehand is optional rather than required.

```
panel  --chrome.runtime.sendMessage-->  service worker  --POST /cover-letter-->  backend
```

The round trip goes through the service worker rather than straight out of the
panel. An MV3 content script's `fetch` carries the *host page's* origin, so the
same call from the panel would be at the mercy of whatever CSP and CORS an
arbitrary job board imposes; the worker fetches under the extension's own
`host_permissions`. Those permissions
([manifest.json](extension/manifest.json)) name `127.0.0.1:8000` and
`localhost:8000` — change `BACKEND_BASE_URL` in
[config/constants.ts](extension/src/config/constants.ts) and they have to change
with it.

| Module | Role |
| --- | --- |
| [utils/messaging.ts](extension/src/utils/messaging.ts) | The panel's side: one call, every failure already flattened into a result |
| [background/messageRouter.ts](extension/src/background/messageRouter.ts) | Dispatches the message in the worker |
| [api/backendClient.ts](extension/src/api/backendClient.ts) | The `fetch` itself |
| [ui/components/CoverLetterView.tsx](extension/src/ui/components/CoverLetterView.tsx) | Renders the result |
| [ui/components/CoverLetterEditor.tsx](extension/src/ui/components/CoverLetterEditor.tsx) | Replaces it while editing |
| [utils/clipboard.ts](extension/src/utils/clipboard.ts) | `copyText`, with an http fallback |
| [utils/pdf.ts](extension/src/utils/pdf.ts) | Renders the PDF and names the file |

Errors never cross the boundary as exceptions. `chrome.runtime.sendMessage`
structured-clones its payload, and an `Error` clones to an empty object, so the
worker replies with `{ ok: false, error }` and the panel renders `error` in the
status line. FastAPI reports its own failures as `{"detail": "..."}` and the
backend writes those details for a human — a missing config file names the path
to fix — so `backendClient` passes them through instead of substituting a status
code.

What the panel shows for each outcome:

| Outcome | UI |
| --- | --- |
| In flight | Button reads *Generating...*, disabled and `aria-busy`, which is also what stops a second request |
| Success | Cover letter section appears |
| Backend unreachable, HTTP error, timeout | Red status line with the backend's own message |
| Empty or non-JSON body | Red status line: the panel treats a blank letter as a failure, not as a result |

The previous letter is cleared when a new request starts: leaving it on screen
next to one in flight makes it ambiguous which vacancy it was written for.

### Editing the letter

**Edit** in the section header swaps the text for a textarea; **Save** writes the
draft back, **Cancel** discards it. The mechanism is the vacancy editor's, for
the same reason: the draft is local to
[`CoverLetterEditor`](extension/src/ui/components/CoverLetterEditor.tsx) and
nothing leaves it until Save, so Cancel needs only to unmount the component —
`coverLetter` was never touched, and the last saved text is what comes back.
There is no separate "edited" copy of the letter and no flag saying whether one
exists. `App` holds one string, Save replaces it, and every later step reads
that, so a manual edit is what gets used from then on.

Two consequences worth knowing. Saving is refused while the textarea is blank —
an empty letter is not a result worth keeping, and Cancel is the way back to the
saved one. And pressing **Generate cover letter** again drops an open draft along
with the letter it was drafted from, since neither has anything left to apply to.

### Copying it and saving it as a PDF

**Copy** and **PDF** sit next to **Edit** in the section header. Both read the
same `coverLetter` string the editor writes to, so they act on the text as
shown — a saved edit is what gets copied and what lands in the PDF, and neither
can reach back to the model's original wording.

`copyText` in [utils/clipboard.ts](extension/src/utils/clipboard.ts) prefers
`navigator.clipboard`, which is only defined in a secure context. Vacancies are
not always served over https, so there is an `execCommand` fallback — deprecated,
but the only thing that works on a plain http page. Its textarea goes into the
*page* document rather than the panel's shadow root, because `execCommand` copies
the document's selection and a selection inside a shadow tree is not visible as
one.

The PDF is built in the page by [jsPDF](https://github.com/parallax/jsPDF) —
A4, Helvetica 11pt, 56pt margins, wrapped on real font metrics with the letter's
own paragraph breaks preserved, and a new page whenever the text runs past the
bottom margin. A blob URL on a synthetic anchor triggers the save, which keeps
the extension off the `downloads` permission; that would otherwise have to be
requested for every site the content script runs on.

File names are `cover-letter-{company}-{role}.pdf`, sanitized by whitelist down
to `[a-z0-9-]` — accents are decomposed and stripped, everything else collapses
to a hyphen, each field is capped at 60 characters, and a field the parser could
not resolve drops out rather than leaving a doubled hyphen. Path separators and
`..` cannot survive that, so the name can never escape the download directory.
`cover-letter.pdf` is what you get when neither field is known.

One cost worth knowing: jsPDF takes `dist/content.js` from 210 kB to 993 kB
(303 kB gzipped). It bundles into the single IIFE the content script needs, with
no separate chunks, so it loads — but it is by far the largest thing in the
extension.

One caveat inherited from MV3: the service worker can be evicted while idle, and
a slow model keeps the request in flight for tens of seconds. If the worker is
torn down mid-request the panel reports that the worker did not respond, and the
fix is to press the button again. The client gives up at 90s regardless.

## Vacancy parsing

`parseVacancy(document)` in
[extension/src/parser/VacancyParser.ts](extension/src/parser/VacancyParser.ts)
returns a [`Vacancy`](extension/src/models/Vacancy.ts) — `company`, `role`,
`location`, `description`, `skills`, `url` — using only the page already loaded
in the browser. No network call, no LLM.

Sources, highest confidence first:

1. **JSON-LD** (`JsonLdParser`) — schema.org `JobPosting`. Handles a bare
   object, an array, an `@graph` wrapper, several blocks on one page, and blocks
   that are not valid JSON. Formats `jobLocation` addresses and turns
   `jobLocationType: TELECOMMUTE` into `Remote (…)`. For `skills` it reads
   schema.org `skills`, then `experienceRequirements`, then `qualifications`,
   accepting a string, a `DefinedTerm` or an array of either.
2. **Site-specific DOM** — not implemented yet; ATS parsers slot in here.
3. **Metadata** (`MetaParser`) — `og:*`, `twitter:*`, `document.title`. It has
   no source for `skills`: no metadata convention carries them, and `keywords`
   is SEO filler often enough that reading it would suppress a better DOM
   match. Only the ad-hoc `og:skills`/`job:skills`/`skills` names are tried.
4. **Generic DOM heuristics** (`GenericDomParser`) — `h1`, `main`, `article`,
   `[class*="job-title"]` and friends, skipping `nav`/`footer`/`aside` and
   hidden elements. `skills` looks for `[itemprop="skills"]`,
   `[class*="skill"]`, `[class*="qualification"]` and `[class*="requirement"]`,
   ignoring elements that merely label a section (an `<h3>Key skills</h3>`) and
   capping the match so a loose selector cannot return a page-sized wrapper.
5. **Labelled sections** (`SkillsSectionParser`, `skills` only) — for pages that
   name no container at all and mark their sections with bold text instead.

`VacancyMerger` picks, per field, the first source that produced a non-empty
value, so priority is expressed purely by argument order.

`description` is the one exception to that ranking. JSON-LD still wins outright,
but between metadata and the generic DOM the *more complete* value wins:
`og:description` is a truncated blurb, whereas the DOM fallback is usually the
whole posting body. A short-but-present description is the worst outcome — it
looks usable, so it would suppress the LLM fallback described below.

`skills` is best-effort by design, and has one strategy the other fields do not.
Where a posting names no container — the list is a run of sibling text nodes
under a `<b>Skills</b>` rather than the subtree of any element — no selector can
reach it, because the sections are delimited visually and not structurally.
`SkillsSectionParser` handles that shape by anchoring on the *label text*: it
matches a bold or heading element against a small vocabulary (`Skills`,
`Requirements`, `Advantageous`, `Nice to have` and about a dozen more), then
walks forward over its siblings until the next label, breaking lines on `<br>`
and on bullet characters. The label is kept with its section, since
"Advantageous" and "Requirements" do not mean the same thing.

That vocabulary is deliberately small and English-only, and it is not meant to
grow. It covers the common shape; anything else — another language, an unusual
heading, skills stated in prose — is left to the LLM fallback, and `skills`
stays `null`. The panel shows that as *Not found*, so a missing value is
visible and correctable rather than silently absent.

**`url` is never parsed.** It is read from `window.location.href` and copied
into the result untouched; a source that tries to supply a `url` is ignored.

`PageTextExtractor.extractRelevantPageText(document)` returns cleaned page text
(scripts, styles, nav, footer, cookie banners and hidden content removed,
whitespace normalized). `parseVacancy` does not call it; `App` does, and only
when the fallback is about to run.

[`App`](extension/src/ui/App.tsx) is the only caller: **Show info** parses the
page, and **Generate cover letter** parses it too when nothing is in state yet.

### LLM fallback for missing fields

The deterministic parsers always run first and their result is shown
immediately. Only then, if a required field came back empty, does the panel ask
the backend — and only about those fields.

```
parse locally  ->  url from window.location.href  ->  which required fields are empty?
                                                      |
                                    none ------------>+--> done, local result stands
                                                      |
                                    some ------------>  cleaned page text
                                                        -> POST /parser
                                                        -> fill empty fields only
```

The model is never given the URL as a source. It cannot open one, so the request
carries the evidence with the question: the cleaned page text from
`PageTextExtractor`, the fields already resolved, and the names of the ones that
are not. The URL is sent as an identifier and the prompt says so.

| Module | Role |
| --- | --- |
| [parser/requiredFields.ts](extension/src/parser/requiredFields.ts) | The two lists, and which of them a vacancy is missing |
| [parser/shouldUseLlmFallback.ts](extension/src/parser/shouldUseLlmFallback.ts) | The single gate to an LLM call |
| [parser/applyLlmFallback.ts](extension/src/parser/applyLlmFallback.ts) | `mergeLlmFallback` — fills empty fields, overwrites none |

Two lists, not one. `REQUIRED_PARSER_FIELDS` is all six fields, mirroring
`config/required-parser-fields.json`: that is what a complete parse must
produce. `LLM_FALLBACK_FIELDS` is the same list minus `url`, because `url` is
required of a parse but can never be the model's job — it comes from the address
bar, and a guess could only make it worse. `url` is dropped defensively in three
places: it is filtered out of the missing-field list, it is not in
`VACANCY_TEXT_FIELDS` so `mergeLlmFallback` never touches it, and the backend
returns `422` if it is requested anyway.

**The fallback only fills.** A value found by the deterministic parsers, or typed
by hand, always wins over the model's. The merge runs field by field over the
current vacancy and skips any that already holds text, so a hand-edit made while
the request is in flight survives it too.

A failed lookup is not a failed parse: the deterministic result stays on screen
and the error goes to the status line, leaving the gaps for the user to fill in.
Fields the model could not support from the page are reported as *Still not
found* rather than quietly left blank.

## Configuration

[config/](config/) holds the filled-in configuration and is git-ignored in full;
[config-templates/](config-templates/) is its committed skeleton — same files,
same keys, every value blanked. To set up, copy the templates across and fill
them in:

```bash
cp -r config-templates config          # then fill in config/.env and the rest
```

`config/.env` is the index, and its values are blank in the template — including
the file names, which have to be filled in alongside the credentials. The names
to use are the file names sitting next to `.env` in the same directory.

No config file is named anywhere in the code. Each loader asks for a key and
gets whatever that key points at, so renaming a file is an edit to `config/.env`
and nothing else.

| Key in `config/.env` | Points at | Used by |
| --- | --- | --- |
| `LLM_API_KEY` | *(the key itself, not a file)* | The LLM client |
| `LLM_MODEL` | *(the model id)* | The LLM client |
| `CANDIDATE_PROFILE` | CV data the cover letter is written from | `POST /cover-letter` |
| `COVER_LETTER_PROMPT` | Predetermined rules, passed to the model verbatim | `POST /cover-letter` |
| `PARSER_PROMPT` | Prompt for the LLM parser fallback | `POST /parser` |
| `REQUIRED_PARSER_FIELDS` | Fields a parse must produce | `POST /parser` |
| `LOG_FIELDS` | Columns written to the application ledger | Later milestone |
| `GOOGLE_SHEETS_CONFIG` | Target spreadsheet and worksheet | Later milestone |
| `GOOGLE_CREDENTIALS_PATH` | Service-account key | Later milestone |

Values are bare file names, read relative to the directory `.env` itself lives
in. An absolute path or one starting with `~` is honoured as written, which is
how a service-account key can be kept outside the repository altogether.

The two files the backend reads today are read on every request rather than
cached, so editing the profile or the prompt takes effect without a restart.

## Backend

FastAPI on Python 3.12. Needs a populated `config/` — see Configuration above.

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows; source .venv/bin/activate elsewhere
pip install -r requirements.txt
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

Interactive docs at `http://127.0.0.1:8000/docs`, liveness at `/health`.

### `POST /cover-letter`

Takes the vacancy the panel is currently showing — the same shape as
[`Vacancy`](extension/src/models/Vacancy.ts), where every field but `url` may be
`null`:

```json
{
  "company": "Example Company",
  "role": "Backend Engineer",
  "location": "Remote",
  "description": "...",
  "skills": "...",
  "url": "https://..."
}
```

Returns:

```json
{ "coverLetter": "..." }
```

A missing or unreadable config file is `500` with the offending path in
`detail`; anything the model does wrong — no key, timeout, refusal, empty
completion — is `502`. The extension surfaces `detail` verbatim.

The flow is one path per module:
[`api/cover_letter.py`](backend/app/api/cover_letter.py) validates the body,
[`services/cover_letter_service.py`](backend/app/services/cover_letter_service.py)
loads the profile and the rules,
[`prompts/cover_letter_prompt.py`](backend/app/prompts/cover_letter_prompt.py)
combines them with the vacancy into a single string, and
[`clients/llm_client.py`](backend/app/clients/llm_client.py) sends it.

The file `COVER_LETTER_PROMPT` names is passed verbatim and tells the model it
will receive two named inputs, `candidateProfile` and `vacancy`; the prompt builder appends
exactly those two labels followed by JSON, so the labels there and the wording
in the rules file have to stay in step. Vacancy fields the parser could not
resolve are dropped rather than sent as `null` — the rules forbid inventing
detail, and an explicit null invites a sentence apologizing for the gap.

### `POST /parser`

The LLM fallback. Takes the page along with the question, because the model
cannot open a URL:

```json
{
  "url": "https://example.com/job/123",
  "pageText": "cleaned visible vacancy page text...",
  "parsedVacancy": { "company": null, "role": "Backend Engineer", "url": "..." },
  "missingFields": ["company", "location"]
}
```

Returns only what was asked about. A field that was requested but could not be
supported by the page is present and `null`; one that was not requested is
absent entirely:

```json
{ "company": "Example Company", "location": null }
```

`missingFields` is validated twice. The schema rejects `url` and any name that
is not a vacancy text field with `422`;
[`llm_parser_service`](backend/app/services/llm_parser_service.py) then checks
the rest against `REQUIRED_PARSER_FIELDS` from `config/.env`, so trimming that
file narrows what the model is allowed to answer about. `500` still means a
config file is missing, `502` still means the model failed — including when it
replies with something that is not a JSON object.

Three things keep an invented value from reaching the vacancy. The reply is
requested in JSON mode, falling back to a plain call for models that reject the
parameter and tolerating a code fence if one comes back. The result dict is
built from the *request*, so a key the caller did not ask about cannot appear
however insistently the model offers it. And anything that is not usable text —
a number, an object, a blank string — becomes `null`, on the grounds that a
field the model got wrong-shaped is a field it did not resolve.

[`parser_prompt.py`](backend/app/prompts/parser_prompt.py) appends an output
contract after the configured `PARSER_PROMPT` text. That duplication is
deliberate: the prompt file is user-owned and may be reworded, but the four
guarantees the caller depends on — requested fields only, evidence from the
supplied text only, `null` when unknown, nothing invented — have to survive
that. Page text is truncated at 24 000 characters when building the prompt, and
at 40 000 in the extension before it ever crosses the message channel.

### Credentials

`LLM_API_KEY` is read in
[`config/settings.py`](backend/app/config/settings.py) and nowhere else. The
extension never holds the key and never sees it: it posts the vacancy, the
backend calls the model.

That module reads `config/.env` case-sensitively, and its uppercase fields are
the keys of that file spelled exactly as they appear there — lowercase fields are
internal and have no key. None of the file-name fields carries a default: a
default would mean a rename in `config/.env` silently kept working against the
old file. An unset key fails with the key's own name in the message.

`LLM_TEMPERATURE`, `LLM_MAX_TOKENS` and `LLM_TIMEOUT_SECONDS` are the exception —
they are tuning rather than wiring, are absent from `config-templates/.env`, and
fall back to `0.7`, `600` and `60`. Add them to `config/.env` to override.

CORS is open (`*`). The content script runs on arbitrary vacancy sites, so its
requests carry the page's origin and there is no list to enumerate. The server
is expected to be local-only; do not expose it as-is.

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest tests -q
```

They stub the LLM call, so they need no key and cost nothing.

## Daily vacancy search

[backend/app/vacancy_search/](backend/app/vacancy_search/) is a separate job,
independent of the API server. It reads the sources listed in the file
`VACANCY_SOURCES` points at, skips the vacancies earlier runs already judged,
drops those that miss the required keywords, and asks the LLM how well each
remaining one fits the CV in `CANDIDATE_PROFILE`. Every vacancy above
`VACANCY_MATCH_THRESHOLD` (50 unless overridden, strictly above) is printed and
appended as one JSON line to the file `VACANCY_MATCHES` points at.

```bash
cd backend
.venv/Scripts/python -m app.vacancy_search run        # search once, now
.venv/Scripts/python -m app.vacancy_search schedule   # every day at VACANCY_SEARCH_TIME (09:00)
```

`schedule` is a long-running process and does nothing while the machine sleeps
or the process is stopped. To survive reboots, register `run` with Windows Task
Scheduler instead:

```powershell
schtasks /Create /TN "Applicator vacancy search" /SC DAILY /ST 09:00 `
  /TR "cmd /c cd /d C:\personal\applicator\backend && .venv\Scripts\python -m app.vacancy_search run >> ..\config\vacancy-search.log 2>&1"
```

### Keys in `config/.env`

| Key | Points at |
| --- | --- |
| `VACANCY_SOURCES` | Resources file, e.g. `vacancy-sources.json` |
| `VACANCY_SEARCH_STATE` | State file the job creates and keeps, e.g. `vacancy-search-state.json` |
| `VACANCY_MATCHES` | Output file the job appends to, e.g. `vacancy-matches.jsonl` |
| `LINKEDIN_LI_AT` | Value of the `li_at` cookie of a logged-in LinkedIn session |
| `LINKEDIN_JSESSIONID` | Value of the `JSESSIONID` cookie of the same session |

`VACANCY_MATCH_THRESHOLD` and `VACANCY_SEARCH_TIME` are optional overrides.

### The resources file

```json
{
  "requiredKeywords": [["java"], ["remote", "удалён", "удален", "дистанцион", "TELECOMMUTE"]],
  "requestDelaySeconds": 1.0,
  "sources": [
    { "name": "hirehi", "type": "hirehi", "url": "https://hirehi.ru/?...&search=java", "maxPages": 3 },
    { "name": "habr-career", "type": "habr", "url": "https://career.habr.com/vacancies?q=java&type=all", "maxPages": 4 },
    { "name": "linkedin-posts-en", "type": "linkedin_posts", "keywords": "hiring java developer remote",
      "datePosted": "past-24h", "maxResults": 30, "queryId": "voyagerSearchDashClusters.<hash>" }
  ]
}
```

`requiredKeywords` reads as AND of ORs: every group needs at least one of its
words somewhere in the vacancy, case-insensitively. Each source takes
`"enabled": false` to switch it off.

| Type | How it is read |
| --- | --- |
| `hirehi` | The search page as configured, then `&page=2`, `&page=3`; each vacancy page's JSON-LD for the description |
| `habr` | `/api/frontend/vacancies` with the configured URL's query; each vacancy page's JSON-LD for the description |
| `linkedin_posts` | LinkedIn's internal search API, logged in with the two cookies above |

LinkedIn has no public API for posts. The `linkedin_posts` source uses the
website's own undocumented endpoint, which is against LinkedIn's User Agreement
and can get the account restricted; keep `maxResults` low. `queryId` changes
when LinkedIn redeploys: on HTTP 400 or 404, copy the current
`voyagerSearchDashClusters.<hash>` from a content search request in the
browser's dev tools. On 401, 403 or a redirect, the cookies have expired.

Each vacancy is judged once. Its key is stored in the state file whether it
matched or not, so later runs only pay for new ones; a vacancy whose page or LLM
call failed is retried on the next run.

## Design notes

- **Toolbar-triggered UI.** The manifest declares no `default_popup`, so
  `chrome.action.onClicked` fires and the service worker messages the content
  script to toggle the panel. Nothing renders on a page until the icon is
  clicked.
- **Shadow DOM.** The panel mounts into a shadow root, so host-page CSS cannot
  reach the UI and the UI's CSS cannot leak onto the page.
- **Permissions.** Only `activeTab`, granted at the moment the icon is clicked.
  The content script is declared for `http://*/*` and `https://*/*` because
  vacancies live on arbitrary sites.
- **One entry point per Vite pass.** A content script runs as a classic script
  and cannot import chunks, so `content` and `background` are built separately
  (see `extension/vite.config.ts`) — a single multi-entry build would hoist
  their shared imports into a chunk that the content script could not load.
