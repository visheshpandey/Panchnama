# Panchnama

**Every answer, on record.**

Panchnama answers questions about a case using only its records: reports, statements, chats, call logs and door logs. Every answer cites the exact line it came from. When records disagree, it says so. When they don't hold the answer, it says that too, instead of guessing.

*Hackday 2.0, ForensicTech track, problem statement FOR06: Ask Questions Across Evidence*

> A *panchnama* is the written record of a scene or search made in front of witnesses in Indian police work.

![Overview: conflicts to check first, people, disputed times and records](docs/screenshots/overview.png)

All people, places and records here are fictional (case PN-2026-117, "Harbor City").

## Start it

You need Python 3.11 or newer. No API key or internet connection is needed once it is installed.

**Windows:** double-click `start.bat`

**macOS or Linux:** `./run.sh`

Then open http://localhost:8000. To do it by hand:

```bash
git clone https://github.com/visheshpandey/Panchnama.git
cd Panchnama
pip install -r requirements.txt
uvicorn app.main:app --app-dir backend
```

## Try these questions

| Question | What happens |
|---|---|
| Where was Karan Mehta at 11:47 PM on 14 November? | Matches 11:47 PM to a call record at 23:47, links the phone number to its owner, and shows three conflicts with his alibi |
| How many drives were stolen? | The FIR says 3, the lab report says 4, and both are shown |
| Who paid Dev Rathore and how much? | Chat and bank records support the same answer |
| Was a weapon used during the burglary? | No record mentions a weapon, so it declines to answer |

Press **Ctrl+K** and type `9000077889` to find out whose phone it is.

![An answer with its source record open beside it](docs/screenshots/ask.png)

## What it does

- **Cited answers.** Each sentence links to its record, opened beside the answer with the line highlighted.
- **Declines to guess.** If the question's key terms aren't in the records, it says what is missing.
- **Confidence you can read.** A score from evidence strength and the number of independent records. Conflicts lower it.
- **Finds contradictions.** Six checks: whereabouts, denied contact, vehicles, head counts, quantities and opposite claims.
- **One timeline.** Dates written in many styles (`14/11/2026 23:47`, `1015 hrs`, `around midnight`, unix time) on one clock.
- **Links phones to people.** Call records that show only numbers can still be found by name.
- **Search across the case.** People, numbers, files, contradictions and record text from one box.
- **Tamper checks.** SHA-256 for every file, and a hash-chained activity log that shows where it was altered.
- **Case brief.** Chosen answers, contradictions, timeline and file hashes in one Markdown file.

![Contradictions compared side by side](docs/screenshots/contradictions.png)

## How it works

```mermaid
flowchart LR
  A["Records<br/>txt, csv, json, md, log"] --> B["Split into passages<br/>with line numbers"]
  B --> C["Search<br/>BM25 + TF-IDF"]
  B --> D["People, phones,<br/>places"]
  B --> E["Timeline"]
  D --> F["Contradiction checks"]
  E --> F
  C --> G["Is it supported?"]
  F --> G
  G -->|yes| H["Cited answer<br/>and confidence"]
  G -->|no| I["Not in the records"]
```

**Built with** Python, FastAPI, scikit-learn and plain JavaScript. There is no build step.

## Project structure

```
Panchnama/
├── backend/app/
│   ├── main.py            FastAPI app, serves the API and the pages
│   ├── config.py          Settings, all changeable by environment variable
│   ├── state.py           The shared case engine
│   ├── api/routes.py      API routes
│   └── core/              Reading, search, answers, contradictions, timeline, log, brief
├── frontend/
│   ├── index.html
│   └── assets/            css, js (one file per page in js/views), vendor
├── data/
│   ├── case_files/        12 fictional records
│   └── case_meta.json     Case details and names
├── index.py               Entry point for Vercel
├── render.yaml            Render settings
├── Dockerfile
├── start.bat, run.sh      Start the app locally
├── tests/                 Engine and API tests
└── docs/                  Demo script, UI plan, screenshots
```

API reference: http://localhost:8000/docs while the app is running.

## Optional: AI wording

By default, answers quote the records directly. To have an AI model word them, put a key for any OpenAI-compatible service (Groq by default) after `LLM_API_KEY=` in `.env` and restart. The question and the quoted evidence are then sent to that service. An answer without valid citations is thrown away and the direct quote is shown instead.

## Tests

```bash
python -m pytest -q
```

## Deploy

- **Render (recommended):** New, Blueprint, choose this repository. `render.yaml` sets it up on the free plan.
- **Vercel:** Add New, Project, import this repository, and keep the default settings. `index.py` is the entry point.
- **Docker:** `docker build -t panchnama . && docker run -p 8000:8000 panchnama`

On Render's free plan, uploads and the activity log are cleared when the service restarts. On Vercel they are temporary and can differ between requests, so use Render to demonstrate uploads. The 12 sample records are always there.

There is no login. Anyone with the link can ask questions and upload files, so use only fictional data on a public site.

## Responsible use

A contradiction is a lead for a person to review, not proof of wrongdoing. Use fictional or authorised data only.

## Credits

[vis-network](https://github.com/visjs/vis-network), [Inter](https://github.com/rsms/inter) and [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) are bundled so the app works offline.
