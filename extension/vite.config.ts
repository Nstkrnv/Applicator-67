import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import react from '@vitejs/plugin-react';
import { defineConfig, type Plugin } from 'vite';

/**
 * One Vite pass builds one entry point. An MV3 content script is executed as a
 * classic script and cannot import chunks, so it must be a single
 * self-contained file -- which rules out a shared multi-entry build, where
 * rollup hoists anything both entries import into a common chunk.
 *
 * scripts/build.mjs drives the passes and sets BUILD_TARGET.
 */
const TARGETS = {
  content: { entry: 'src/content/index.tsx', format: 'iife' },
  // The service worker is registered with "type": "module".
  background: { entry: 'src/background/index.ts', format: 'es' },
} as const;

type TargetName = keyof typeof TARGETS;

function resolveTarget(): TargetName {
  const name = process.env.BUILD_TARGET;
  if (name === 'content' || name === 'background') {
    return name;
  }
  throw new Error(
    `BUILD_TARGET must be one of: ${Object.keys(TARGETS).join(', ')} (got ${String(name)}). ` +
      'Run "npm run build" or "npm run dev" instead of calling vite directly.',
  );
}

/**
 * manifest.json lives at the extension root (not in public/) so it sits next to
 * the sources it describes. Copy it into dist/ on every build.
 */
function copyManifest(): Plugin {
  let manifestPath = '';

  return {
    name: 'jaa:copy-manifest',
    apply: 'build',
    configResolved(config) {
      manifestPath = resolve(config.root, 'manifest.json');
    },
    buildStart() {
      this.addWatchFile(manifestPath);
    },
    generateBundle() {
      this.emitFile({
        type: 'asset',
        fileName: 'manifest.json',
        source: readFileSync(manifestPath, 'utf8'),
      });
    },
  };
}

export default defineConfig(({ mode }) => {
  const isDev = mode === 'development';
  const targetName = resolveTarget();
  const target = TARGETS[targetName];

  return {
    plugins: [react(), ...(targetName === 'content' ? [copyManifest()] : [])],
    build: {
      outDir: 'dist',
      // Each pass writes into the same dist/; scripts/build.mjs clears it once.
      emptyOutDir: false,
      target: 'es2022',
      minify: !isDev,
      sourcemap: isDev,
      rollupOptions: {
        input: resolve(import.meta.dirname, target.entry),
        output: {
          format: target.format,
          entryFileNames: `${targetName}.js`,
          assetFileNames: 'assets/[name][extname]',
        },
      },
    },
  };
});
