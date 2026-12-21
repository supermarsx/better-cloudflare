/** Mermaid 13 no longer includes KaTeX. Keep the entire lockfile above the historical advisory floor if another consumer brings it back. */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const repositoryRoot = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
);

/** First version the advisory does not affect. GHSA-238p-pmpm-9mq7. */
const PATCHED_KATEX = [0, 18, 2] as const;

function readJson(relative: string): Record<string, unknown> {
  return JSON.parse(
    fs.readFileSync(path.join(repositoryRoot, relative), "utf8"),
  ) as Record<string, unknown>;
}

/** Leading `major.minor.patch` of a range such as `^0.16.47` or `0.19.0`. */
function leadingVersion(range: string): [number, number, number] {
  const match = /(\d+)\.(\d+)\.(\d+)/.exec(range);
  assert.ok(match, `could not read a version out of ${JSON.stringify(range)}`);
  return [Number(match[1]), Number(match[2]), Number(match[3])];
}

function isBelow(
  a: readonly [number, number, number],
  b: readonly [number, number, number],
): boolean {
  if (a[0] !== b[0]) return a[0] < b[0];
  if (a[1] !== b[1]) return a[1] < b[1];
  return a[2] < b[2];
}

test("the retired Mermaid KaTeX override is not reintroduced", () => {
  const pkg = readJson("package.json");
  const overrides = pkg.overrides as Record<string, unknown> | undefined;
  assert.equal(overrides?.katex, undefined);
  assert.equal(
    (overrides?.mermaid as Record<string, unknown> | undefined)?.katex,
    undefined,
  );
});

test("no installed dependency resolves an affected KaTeX", () => {
  const lock = readJson("package-lock.json");
  const packages = lock.packages as Record<string, { version: string }>;
  for (const [location, entry] of Object.entries(packages)) {
    if (
      location.endsWith("/node_modules/katex") ||
      location === "node_modules/katex"
    ) {
      assert.ok(
        !isBelow(leadingVersion(entry.version), PATCHED_KATEX),
        location,
      );
    }
  }
});
