/**
 * Builds the extension, one entry point per Vite pass (see vite.config.ts for
 * why they cannot share a build). Pass --watch to rebuild on change.
 */
import { spawn } from 'node:child_process';
import { rmSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const TARGETS = ['content', 'background'];

const watch = process.argv.includes('--watch');
const extensionDir = fileURLToPath(new URL('..', import.meta.url));
const viteBin = fileURLToPath(new URL('../node_modules/vite/bin/vite.js', import.meta.url));

function runVite(target) {
  const args = [viteBin, 'build'];
  if (watch) {
    args.push('--watch', '--mode', 'development');
  }

  return new Promise((resolvePass, rejectPass) => {
    const child = spawn(process.execPath, args, {
      cwd: extensionDir,
      env: { ...process.env, BUILD_TARGET: target },
      stdio: 'inherit',
    });

    child.on('error', rejectPass);
    child.on('exit', (code) => {
      if (code === 0) {
        resolvePass();
      } else {
        rejectPass(new Error(`vite build failed for "${target}" (exit code ${code})`));
      }
    });
  });
}

rmSync(new URL('../dist/', import.meta.url), { recursive: true, force: true });

if (watch) {
  // Watchers never exit, so they have to run side by side.
  await Promise.all(TARGETS.map(runVite));
} else {
  for (const target of TARGETS) {
    await runVite(target);
  }
}
