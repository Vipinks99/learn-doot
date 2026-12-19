#!/usr/bin/env node
// Generate src/design-system/tokens.css from the vendored design-system tokens.json.
// Usage: node scripts/build-tokens.mjs [--check]
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const src = resolve(root, 'src/design-system/tokens.json');
const out = resolve(root, 'src/design-system/tokens.css');
const tokens = JSON.parse(readFileSync(src, 'utf8'));

const themes = tokens.color.themes.map((t) => t.id);
const [primary] = themes;
const alias = (value) => {
  const match = /^\{([A-Za-z0-9_.-]+)\}$/.exec(value);
  return match ? `var(--${match[1]})` : value;
};
const colorValue = (token, theme) => {
  const v = token.value;
  if (typeof v === 'string') return alias(v);
  return alias(v[theme] ?? v[primary]);
};

const lines = (entries) => entries.map(([name, value]) => `  --${name}: ${value};`).join('\n');

const base = [];
for (const token of tokens.color.tokens) base.push([token.name, colorValue(token, primary)]);
for (const [name, value] of Object.entries(tokens.type.families ?? {})) base.push([`font-${name}`, value]);
for (const family of Object.keys(tokens)) {
  if (['name', 'version', 'meta', 'color', 'type'].includes(family)) continue;
  for (const token of tokens[family].tokens ?? []) {
    const value = typeof token.value === 'number' && token.value !== 0 && family !== 'zIndex'
      ? `${token.value}px`
      : String(token.value);
    base.push([token.name, value]);
  }
}

const themeBlocks = themes.slice(1).map((theme) => {
  const overrides = tokens.color.tokens
    .filter((t) => typeof t.value === 'object' && t.value[theme] && t.value[theme] !== t.value[primary])
    .map((t) => [t.name, alias(t.value[theme])]);
  return `/* ${theme} theme: opt-in with <html data-theme="${theme}">. */\n[data-theme="${theme}"] {\n${lines(overrides)}\n}`;
});

const css = `/* ${tokens.name} — generated from tokens.json by scripts/build-tokens.mjs. Do not edit. */
:root {
${lines(base)}
}

${themeBlocks.join('\n\n')}
`;

if (process.argv.includes('--check')) {
  const current = readFileSync(out, 'utf8');
  if (current !== css) {
    console.error('src/design-system/tokens.css is out of date. Run: npm run tokens');
    process.exit(1);
  }
  console.log('tokens.css is up to date');
} else {
  writeFileSync(out, css);
  console.log(`wrote ${out}`);
}
