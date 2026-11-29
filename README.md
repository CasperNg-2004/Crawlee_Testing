# Google Maps café and drinks data pipeline

A Windows/Node.js Crawlee and Playwright pipeline for collecting public Google
Maps café and drinks data in Malaysia, classifying photos with CLIP, reading menu
photos with RapidOCR, structuring OCR menu evidence, and comparing photographed
menus with Google's typed menus.

## Pipeline at a glance

```mermaid
flowchart TD
    login["npm run login<br/>Sign in to the dedicated Chrome profile (once)"]
    input[/"Places to scrape<br/>PLACE_IDS / PLACE_URLS, or QUERIES + AREAS"/]

    subgraph main["Main process: two commands, no manual step"]
        runscrape["npm run run:scrape<br/>Scrape Google Maps, then classify photos (CLIP)<br/>and read menu photos (RapidOCR)"]
        scraped[("scraper/ + photo-classification/<br/>restaurants.json · CSV · Excel · photo list<br/>photo categories and menu OCR")]
        runreport["npm run run:report<br/>Parse menu photos → match with Google's typed menu<br/>→ build the workbook"]
        workbook[("menu-check.xlsx<br/>Summary · Items · Review · Photos · Metrics · Info")]
    end

    subgraph accuracy["Accuracy check: only when you want it"]
        label{{"npm run accuracy:label<br/>You confirm each photo's category"}}
        score["npm run accuracy:score<br/>Model accuracy, menu precision and recall"]
    end

    login --> runscrape
    input --> runscrape
    runscrape --> scraped
    scraped --> runreport
    runreport --> workbook
    scraped -.-> label
    label -.-> score
    label -. "run:report again uses<br/>your confirmed menus" .-> runreport

    classDef manual fill:#fff4ce,stroke:#c9a227,color:#3d3100
    classDef output fill:#e3f1e6,stroke:#3d8b50,color:#123d1c
    classDef opt fill:#f1f1f1,stroke:#999,stroke-dasharray:4 3,color:#444
    class login,label manual
    class scraped,workbook output
    class score opt
```

Yellow steps need you; green boxes are the outputs. Both main commands use the
newest `output\Running#N` folder, so there are no paths to type.

Without the accuracy check, `run:report` uses the model's menu-photo guesses.
After `accuracy:label`, running `run:report` again uses the menus you
confirmed. The workbook's Info sheet always says which was used.

Every stage of one run is saved together in a numbered folder:

```text
output\Running#N\
├── scraper\
├── photo-classification\
└── photo-analysis\
```

## Documentation

Detailed instructions live in the [`docs/`](docs/README.md) folder:

| Guide | Contents |
| --- | --- |
| [Documentation index](docs/README.md) | Pipeline diagram and command order. |
| [Setup and Google login](docs/setup-and-login.md) | Requirements, installation, technologies, and dedicated profile. |
| [Scraper guide](docs/scraper-guide.md) | Inputs, `.env`, safe runs, menus, photos, and safety stops. |
| [Photo classification](docs/photo-classification.md) | CLIP, manual labels, evaluation, and OCR-box images. |
| [OCR and menu parsing](docs/paddleocr-and-menu-parsing.md) | OCR engines, structured parsing, unpaired prices, and ground truth. |
| [Menu matching](docs/menu-matching.md) | Matching rules, statuses, metrics, and `menu-check.xlsx`. |
| [Output reference](docs/output-reference.md) | Folder layout, record schema, and workbook sheets. |
| [Troubleshooting](docs/troubleshooting.md) | Memory, profiles, blocks, runtime, and known gaps. |

## Quick start

### 1. Install once

```powershell
npm install
npx playwright install chromium
Copy-Item .env.example .env
npm run setup:paddleocr
```

`setup:paddleocr` creates `.venv-paddleocr` with both RapidOCR (default) and
PaddleOCR (alternative engine).

### 2. Sign in to the dedicated Maps profile

```powershell
npm run login
```

Sign in manually, confirm that a Maps place shows Menu and Photos, and close
every Chrome window opened by the login command.

### 3. Configure `.env`

Use direct client inputs:

```dotenv
PLACE_IDS=ChIJ...|ChIJ...
PLACE_URLS=
MAX_PLACES=20
```

Or clear the direct inputs and use discovery:

```dotenv
QUERIES=cafes|drink
AREAS=Kuala Lumpur City Centre|Bukit Bintang, Kuala Lumpur|Bangsar, Kuala Lumpur
MAX_PLACES=20
```

`MAX_PLACES` is one shared final cap, not a per-area limit.

### 4. Run the pipeline

```powershell
npm run run:scrape
npm run run:report
```

`run:scrape` runs the scraper and then photo analysis. `run:report` parses the
menu photos, matches them with Google's typed menus, and builds:

```text
output\Running#N\photo-analysis\menu-matching\xlsx\menu-check.xlsx
```

To build the report for an older run: `npm run run:report -- "output\Running#2"`.

### 5. Optional: check accuracy

```powershell
npm run accuracy:label
npm run accuracy:score
npm run run:report
```

`accuracy:label` opens a local page where you confirm each photo's category.
`accuracy:score` reports how often the model was right. Running `run:report`
again rebuilds the workbook using your confirmed menu photos.

If a scrape is interrupted, finish it with `npm run resume:safe`, then run
`npm run analyze:photos` and `npm run run:report`.

## Core capabilities

- Area discovery or direct Google place IDs and supported URLs
- Headless and visible browser modes
- Restartable low-memory safe batches
- Typed menus with section, name, description, displayed price, numeric price,
  and currency
- Business details, weekly hours, Popular Times, peaks, and About attributes
- Five photo tabs with photo IDs, full-size URLs, dates, dimensions, and statuses
- Star rating and review count from the place header
- Malaysia brand-size lookup from a verified catalog
- CLIP photo classification, with optional manual labelling to measure accuracy
- RapidOCR text, polygons, prices, sideways-page rotation, and annotated OCR images
- Layout-aware photo-menu parsing
- Deterministic typed-versus-photo menu matching
- JSON, CSV, and Excel exports

Review text is not collected by this pipeline. Review scraping is kept on the
separate `claude/review-scraper` branch.

## Data guarantees

- A place is never excluded because it has no typed Google menu.
- Missing menu dishes, prices, currencies, descriptions, dates, and outlet
  counts are never guessed.
- `menuScrape.tabExists` remains separate from menu status.
- `none` means the UI loaded and absence was confirmed; `failed` means it did
  not load reliably.
- Google blocks, CAPTCHA, and signed-out states stop the run instead of producing
  false `none` results.
- Place ID, feature ID, latitude, longitude, and closure status are preserved.
- Photos keep IDs, full-size URLs, matching tabs, upload dates, width, and height;
  videos are skipped.
- Phone and website remain under `contact`; address stays top-level.
- Failed runs exit non-zero and print `RUN_SUMMARY`.

## Commands

Main process:

| Command | Purpose |
| --- | --- |
| `npm run login` | Open the dedicated profile for manual Google sign-in. |
| `npm run run:scrape` | Scrape a fresh batch, then classify photos and OCR the menus. |
| `npm run run:report` | Parse, match, and build `menu-check.xlsx` for the newest run. |

Accuracy check (optional):

| Command | Purpose |
| --- | --- |
| `npm run accuracy:label` | Confirm photo categories in a local browser. |
| `npm run accuracy:score` | Score the model against your labels. |

Individual steps (used by the commands above; still available):

| Command | Purpose |
| --- | --- |
| `npm run start:safe` | Start a fresh restartable batch. |
| `npm run resume:safe` | Resume the same preserved queue. |
| `npm run scrape:one -- "ChIJ..."` | Scrape one direct place. |
| `npm run start:visible` | Run a visible-browser diagnostic. |
| `npm run analyze:photos` | Classify photos and OCR the menu photos. |
| `npm run analyze:photos:resume` | Resume photo-analysis checkpoints. |
| `npm run label:photos` | Same as `accuracy:label`. |
| `npm run analyze:photos:evaluate` | Same as `accuracy:score`. |
| `npm run parse:menu-ocr -- "<input.json>"` | Parse positioned OCR into menu offers. |
| `npm run match:menus -- ...` | Match typed and photographed menu offers. |
| `npm run export:report` | Rebuild `menu-check.xlsx` (newest run, or pass a `menu-matches.json`). |
| `npm run export:excel` | Rebuild the scraper Excel output. |
| `npm run export:photos` | Rebuild the client photo list. |
| `npm run label:menu-ocr` | Optional: review unpaired OCR price lines. |
| `npm test` | Run the Node.js test suite. |

## Latest verified run (Running#4, 28 Nov 2026)

Measured on 10 places:

- Scraper: 10/10 places, 0 failed; 46 min 40 s including ~22 min of area
  discovery; 382 photos with no missing dates, full-size URLs, or dimensions
- Photo analysis: 300 photos in 7 min 15 s; RapidOCR read 80 of 83 predicted
  menu photos at 3.6 s per photo
- Classification accuracy against manual labels: 86.3% (259/300); menu recall
  95% (60/63), menu precision 72%
- Matching: 39% of Google typed offers found on menu photos, 68.3% price
  agreement (estimated; matching ground truth not yet measured)

See [Troubleshooting and known gaps](docs/troubleshooting.md) before presenting
estimated matching coverage as accuracy.

## Project structure

```text
src/
  main.js                     Main Maps scraper and exports
  safe-run.js                 Restartable batch runner
  login.js                    Dedicated-profile Google sign-in
  analyze-photos.js           CLIP classification and OCR pipeline
  label-photos.js             Photo category labeller (accuracy check)
  run-report.js               run:report: parse → match → workbook
  ocr-visualization.js        Annotated OCR images
  rapidocr-menu.py            RapidOCR worker (default OCR engine)
  paddleocr-menu.py           PaddleOCR worker and shared OCR helpers
  parse-menu-ocr.py           Structured photo-menu parser
  match-menus.py              Typed-versus-photo matcher
  menu-match-report.js        menu-check.xlsx exporter
  label-menu-ocr-unpaired.js  Optional unpaired-price reviewer
config/
  malaysia-chain-counts.json
  menu-matching.json
docs/
  README.md
  setup-and-login.md
  scraper-guide.md
  photo-classification.md
  paddleocr-and-menu-parsing.md
  menu-matching.md
  output-reference.md
  troubleshooting.md
```
