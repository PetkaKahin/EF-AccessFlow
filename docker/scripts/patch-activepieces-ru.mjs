import {
  copyFileSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  renameSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { join } from 'node:path';

const webDirectory = '/usr/src/app/dist/packages/web';
const sourceDirectory = join(webDirectory, 'assets');
const outputDirectory = '/localized-assets';
const files = readdirSync(sourceDirectory, { withFileTypes: true });

if (files.some((file) => !file.isFile())) {
  throw new Error('Unsupported Activepieces web asset layout');
}

const dictionary = JSON.parse(
  readFileSync(join(webDirectory, 'locales', 'ru', 'translation.json'), 'utf8'),
);
if (typeof dictionary['Sign in'] !== 'string' || !dictionary['Sign in']) {
  throw new Error('The Activepieces image has no usable Russian translation');
}

function patchBundle(prefix, pattern, replacement) {
  const bundles = files.filter(({ name }) => name.startsWith(prefix) && name.endsWith('.js'));
  if (bundles.length !== 1) {
    throw new Error(`Expected one Activepieces bundle starting with ${prefix}`);
  }

  const { name } = bundles[0];
  const source = readFileSync(join(sourceDirectory, name), 'utf8');
  if (source.match(pattern)?.length !== 1) {
    throw new Error(`Update the Russian locale patch for this Activepieces image (${name})`);
  }
  return [name, source.replace(pattern, replacement)];
}

// These expressions target the compiled bundles in Activepieces 0.94.0-hotfix.1.
const patches = new Map([
  patchBundle(
    'telemetry-provider-',
    /\breturn ([\w$]+)\.DUTCH=`nl`,\1\.ENGLISH=`en`/g,
    'return $1.RUSSIAN=`ru`,$1.DUTCH=`nl`,$1.ENGLISH=`en`',
  ),
  patchBundle(
    'index-',
    /\{\[([\w$]+)\.CHINESE_SIMPLIFIED\]:`简体中文`,/g,
    '{[$1.RUSSIAN]:`Русский`,[$1.CHINESE_SIMPLIFIED]:`简体中文`,',
  ),
]);

const stagingDirectory = mkdtempSync(join(outputDirectory, '.locale-'));
try {
  for (const { name } of files) {
    const staged = join(stagingDirectory, name);
    if (patches.has(name)) {
      writeFileSync(staged, patches.get(name));
    } else {
      copyFileSync(join(sourceDirectory, name), staged);
    }
  }
  for (const { name } of files) {
    renameSync(join(stagingDirectory, name), join(outputDirectory, name));
  }
} finally {
  rmSync(stagingDirectory, { recursive: true, force: true });
}

console.log('Prepared Activepieces web assets with Russian enabled');
