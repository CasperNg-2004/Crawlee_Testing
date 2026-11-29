import assert from 'node:assert/strict';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import test from 'node:test';
import { countManualLabels, reportInputs, resolveReportRun } from '../src/run-report.js';

async function makeRun(root, number, { analysis = true, restaurants = 'restaurants.json' } = {}) {
  const run = join(root, `Running#${number}`);
  await mkdir(join(run, 'scraper', 'json'), { recursive: true });
  await mkdir(join(run, 'photo-classification', 'json'), { recursive: true });
  await mkdir(join(run, 'photo-classification', 'csv'), { recursive: true });
  if (restaurants) await writeFile(join(run, 'scraper', 'json', restaurants), '[]');
  if (analysis) await writeFile(join(run, 'photo-classification', 'json', 'photo-analysis.json'), '{}');
  return run;
}

test('picks the newest run that already has photo analysis', async () => {
  const root = await mkdtemp(join(process.cwd(), 'test-run-report-'));
  try {
    await makeRun(root, 2);
    const withAnalysis = await makeRun(root, 4);
    await makeRun(root, 5, { analysis: false }); // scraped but not analysed yet
    assert.equal(await resolveReportRun(undefined, root), withAnalysis);
    assert.equal(
      await resolveReportRun(join(root, 'Running#2', 'scraper'), root),
      join(root, 'Running#2'),
    );
    await assert.rejects(resolveReportRun(join(root, 'elsewhere'), root), /not inside/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('uses place.json for one-place runs and fails clearly without scraper data', async () => {
  const root = await mkdtemp(join(process.cwd(), 'test-run-report-'));
  try {
    const one = await makeRun(root, 1, { restaurants: 'place.json' });
    assert.match((await reportInputs(one)).restaurants, /place\.json$/);
    const none = await makeRun(root, 2, { restaurants: null });
    await assert.rejects(reportInputs(none), /No scraper restaurants\.json/);
    const notAnalysed = await makeRun(root, 3, { analysis: false });
    await assert.rejects(reportInputs(notAnalysed), /analyze:photos/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('counts manual labels so the user knows which report they get', async () => {
  const root = await mkdtemp(join(process.cwd(), 'test-run-report-'));
  try {
    const labels = join(root, 'labels.csv');
    assert.deepEqual(await countManualLabels(labels), { labelled: 0, menus: 0 });
    await writeFile(labels, 'photoId,actualCategory\na,menu\nb,food\nc,\nd,Menu\n');
    assert.deepEqual(await countManualLabels(labels), { labelled: 3, menus: 2 });
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
