// Builds menu-check.xlsx for one Running#N folder in a single command:
//   parse menu-photo OCR → match against Google's typed menus → export workbook.
//
//   npm run run:report                       # newest run with photo analysis
//   npm run run:report -- "output\Running#4" # a specific run
//
// It only chains the existing scripts with the right paths; each step can still
// be run on its own. Manual photo labels are used when the run has them;
// otherwise the model's menu predictions are used, and the workbook says so.

import { spawn } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import process from 'node:process';
import { fileURLToPath } from 'node:url';
import { fileExists, parseCsv } from './common-utils.js';
import { findLatestPipelineRun, pipelineRunForFile } from './output-paths.js';

const ANALYSIS = join('photo-classification', 'json', 'photo-analysis.json');
const LABELS = join('photo-classification', 'csv', 'photo-analysis-labels.csv');
const STRUCTURED = join('photo-analysis', 'menu-parsing', 'json', 'structured-menu.json');
const MATCHES = join('photo-analysis', 'menu-matching', 'json', 'menu-matches.json');
const WORKBOOK = join('photo-analysis', 'menu-matching', 'xlsx', 'menu-check.xlsx');
// Sibling scripts, found next to this file rather than the working directory.
const script = (name) => fileURLToPath(new URL(`./${name}`, import.meta.url));

const RESTAURANT_FILES = [
  join('scraper', 'json', 'restaurants.json'),
  join('scraper', 'json', 'place.json'),
];

export async function resolveReportRun(argument, outputRoot) {
  if (argument) {
    const runDirectory = pipelineRunForFile(resolve(argument));
    if (!runDirectory) throw new Error(`${argument} is not inside an output\\Running#N folder.`);
    return runDirectory;
  }
  const runDirectory = await findLatestPipelineRun(outputRoot, ANALYSIS);
  if (!runDirectory) {
    throw new Error(`No Running#N folder under ${outputRoot} has photo analysis yet. Run npm run run:scrape first.`);
  }
  return runDirectory;
}

export async function reportInputs(runDirectory) {
  const analysis = join(runDirectory, ANALYSIS);
  if (!await fileExists(analysis)) {
    throw new Error(`${analysis} was not found. Run npm run analyze:photos for this run first.`);
  }
  let restaurants = null;
  for (const candidate of RESTAURANT_FILES) {
    if (await fileExists(join(runDirectory, candidate))) {
      restaurants = join(runDirectory, candidate);
      break;
    }
  }
  if (!restaurants) throw new Error(`No scraper restaurants.json or place.json was found in ${runDirectory}.`);
  return {
    analysis,
    restaurants,
    labels: join(runDirectory, LABELS),
    structured: join(runDirectory, STRUCTURED),
    matches: join(runDirectory, MATCHES),
    workbook: join(runDirectory, WORKBOOK),
  };
}

// Counts photos a person has labelled. The parser uses manual labels as soon
// as any exist, so this tells the user which kind of report they will get.
export async function countManualLabels(labelsPath) {
  if (!await fileExists(labelsPath)) return { labelled: 0, menus: 0 };
  const rows = parseCsv(await readFile(labelsPath, 'utf8'));
  const labelled = rows.filter((row) => String(row.actualCategory || '').trim());
  return {
    labelled: labelled.length,
    menus: labelled.filter((row) => row.actualCategory.trim().toLowerCase() === 'menu').length,
  };
}

function runStep(label, command, args) {
  return new Promise((resolvePromise, reject) => {
    const started = Date.now();
    console.log(`\n=== ${label} ===`);
    const child = spawn(command, args, { stdio: 'inherit', windowsHide: true });
    child.on('error', (error) => reject(new Error(`${label} could not start: ${error.message}`)));
    child.on('exit', (code) => {
      const seconds = ((Date.now() - started) / 1000).toFixed(1);
      if (code === 0) {
        console.log(`${label} finished in ${seconds} s.`);
        resolvePromise(Number(seconds));
      } else {
        reject(new Error(`${label} failed with exit code ${code} after ${seconds} s.`));
      }
    });
  });
}

async function main() {
  const outputRoot = resolve(process.env.OUTPUT_ROOT?.trim() || 'output');
  const python = resolve(process.env.PHOTO_ANALYSIS_PADDLE_PYTHON?.trim() || '.venv-paddleocr/Scripts/python.exe');
  if (!await fileExists(python)) {
    throw new Error(`Python was not found at ${python}. Run npm run setup:paddleocr first.`);
  }
  const runDirectory = await resolveReportRun(process.argv[2], outputRoot);
  const inputs = await reportInputs(runDirectory);
  const labels = await countManualLabels(inputs.labels);
  const source = labels.labelled
    ? `manual labels (${labels.menus} menu photos confirmed)`
    : 'model predictions (no manual labels; run npm run accuracy:label for a checked report)';
  console.log(`Run: ${runDirectory}`);
  console.log(`Menu photos from: ${source}`);

  const timings = {};
  timings.parse = await runStep('Parse menu photos', python, [script('parse-menu-ocr.py'), inputs.analysis]);
  timings.match = await runStep('Match with Google typed menus', python, [
    script('match-menus.py'), '--restaurants', inputs.restaurants, '--structured', inputs.structured,
  ]);
  timings.export = await runStep('Build menu-check.xlsx', process.execPath, [
    script('menu-match-report.js'), inputs.matches,
  ]);

  console.log(`\nmenu-check.xlsx: ${inputs.workbook}`);
  console.log(`RUN_REPORT_SUMMARY ${JSON.stringify({
    status: 'success',
    run: runDirectory,
    menuPhotoSource: labels.labelled ? 'manual_menu_labels' : 'predicted_menu',
    workbook: inputs.workbook,
    seconds: timings,
  })}`);
}

const isMain = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  main().catch((error) => {
    console.error(`\nRUN_REPORT_ERROR ${error.message}`);
    console.log(`RUN_REPORT_SUMMARY ${JSON.stringify({ status: 'failed', error: error.message })}`);
    process.exitCode = 1;
  });
}
