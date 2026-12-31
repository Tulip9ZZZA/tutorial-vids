#!/usr/bin/env node
/**
 * No-Tasweer Character Pose Engine — CLI launcher.
 *
 * The canonical engine lives in `tutorial_vids/visual/presenter.py`
 * (Python SVG/Playwright rasterizer; single source of truth for the atlas
 * geometry and crown/chin alignment). This launcher shells out to it so the
 * pose sprites can be regenerated from the repo root without remembering the
 * module path:
 *
 *   node scripts/render_atlas_poses.cjs --project demo
 *   node scripts/render_atlas_poses.cjs --project demo --force \
 *        --poses greeting,neutral --atlas assets/character-atlas-8view.svg
 */
const { spawnSync } = require('child_process');
const path = require('path');

const args = process.argv.slice(2);
const repoRoot = path.resolve(__dirname, '..');

function take(flag) {
  const i = args.indexOf(flag);
  if (i === -1) return null;
  const v = args[i + 1];
  args.splice(i, 2);
  return v;
}

const project = take('--project') || 'demo';
const poses = take('--poses');
const atlas = take('--atlas');
const force = args.includes('--force') ? ['--force'] : [];

const pyArgs = ['-m', 'tutorial_vids.visual.presenter_cli',
  '--project', project, ...(poses ? ['--poses', poses] : []),
  ...(atlas ? ['--atlas', atlas] : []), ...force];

const res = spawnSync('python3', pyArgs, {
  cwd: repoRoot, stdio: 'inherit',
  env: { ...process.env, PYTHONPATH: repoRoot },
});

process.exit(res.status || 0);
