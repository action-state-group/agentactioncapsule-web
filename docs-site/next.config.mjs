import { readFileSync } from "node:fs";
import nextra from "nextra";

const site = JSON.parse(readFileSync(new URL("./site.config.json", import.meta.url), "utf8"));

const withNextra = nextra({
  defaultShowCopyCode: true,
  search: {
    codeblocks: false,
  },
  // .md pages (pulled from source repositories at a pinned commit) compile as CommonMark,
  // .mdx pages (this site's own narrative pages) as MDX.
  mdxOptions: {
    format: "detect",
  },
});

export default withNextra({
  output: "export",
  // false: /docs/capsule.html, the URL the hand-built site used, is a real file in the export.
  trailingSlash: false,
  basePath: site.basePath,
  images: {
    unoptimized: true,
  },
  // HTML fragments shared with the pages outside the docs (../fragments/) import as strings.
  webpack(config) {
    config.module.rules.push({ test: /[\\/]fragments[\\/][^\\/]+\.html$/, type: "asset/source" });
    return config;
  },
});
