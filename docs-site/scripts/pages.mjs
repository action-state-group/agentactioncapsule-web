// SPDX-License-Identifier: Apache-2.0
// The pages of the built site, one list for every postbuild script: each .html page Next wrote to
// out/ (not its 404 pages or internal files), as routes relative to the docs basePath.
import { readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

export function builtPages(out, dir = out) {
  const pages = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (name.startsWith("_") || name === "404.html") continue;
    if (statSync(p).isDirectory()) pages.push(...builtPages(out, p));
    else if (name.endsWith(".html")) pages.push(relative(out, p).replace(/\.html$/, ""));
  }
  return pages.sort();
}
