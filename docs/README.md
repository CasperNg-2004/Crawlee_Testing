# Documentation index

This folder contains the detailed operating and reference documentation for the
Google Maps café and drinks data pipeline. Start with setup, then follow the
guides in pipeline order.

| Guide | Use it for |
| --- | --- |
| [Setup and Google login](setup-and-login.md) | Requirements, installation, technologies, PaddleOCR setup, and the dedicated Google profile. |
| [Scraper guide](scraper-guide.md) | Inputs, `.env` configuration, safe runs, one-place runs, safety stops, menus, and photos. |
| [Photo classification](photo-classification.md) | CLIP classification, manual category labels, evaluation, and annotated OCR images. |
| [OCR and menu parsing](paddleocr-and-menu-parsing.md) | OCR engines and records, structured menu parsing, optional unpaired-line review, and ground truth. |
| [Menu matching](menu-matching.md) | Typed-versus-photo matching, status meanings, metrics, and creation of `menu-check.xlsx`. |
| [Output reference](output-reference.md) | Numbered output folders, schemas, field meanings, files, and workbook sheets. |
| [Troubleshooting](troubleshooting.md) | Memory, Chrome profiles, Google blocks, missing data, runtime, and known limitations. |

## Complete pipeline

```text
Google login (once)
    ↓
npm run run:scrape
    Main scraper → restaurants.json / CSV / Excel / photo list
    CLIP photo classification + RapidOCR on menu photos
    ↓
npm run run:report
    Structured menu-photo parsing
    Typed-menu versus photo-menu matching
    menu-check.xlsx
```

Optional accuracy check, at any time after `run:scrape`:

```text
npm run accuracy:label   → confirm photo categories
npm run accuracy:score   → classification accuracy, precision, recall
npm run run:report       → rebuild menu-check.xlsx from the confirmed menus
```

## Normal command order

```powershell
npm run run:scrape
npm run run:report
```

Both commands use the newest `output\Running#N`. For an older run, use
`npm run run:report -- "output\Running#N"`. The individual commands
(`start:safe`, `analyze:photos`, `parse:menu-ocr`, `match:menus`,
`export:report`) remain available for re-running a single step.

To review price lines the parser could not pair with a dish (optional), run
`npm run label:menu-ocr` after parsing and parse again with `--unpaired-labels`;
see [OCR and menu parsing](paddleocr-and-menu-parsing.md).

[Return to the project overview](../README.md)
