// Sidebar order. The groups and titles are the ones the hand-built docs used (tools/build_docs.py TOC);
// Nothing is pulled into the sidebar: the drafts link to the Datatracker, specifications and notes to GitHub.
export default {
  index: "Overview",
  // content/guide/, with its own _meta.js; open in the sidebar so its pages show without a click
  guide: { title: "Adopter guide", theme: { collapsed: false } },
  "-- walkthroughs": { type: "separator", title: "Walkthroughs" },
  "how-it-works": "A record, then a check",
  "how-it-composes": "How it composes",
  "a2a-ap2-example": "A2A + AP2 example",
  "case-study-mesh-llm": "Mesh-LLM",
  "-- check": { type: "separator", title: "Check and build" },
  // hrefs here get the /docs basePath prepended: "/verify-a-capsule" is served at /docs/verify-a-capsule
  "verify-a-capsule": { title: "Verify a capsule", href: "/verify-a-capsule" },
  explore: "Explore a capsule",
  log: "The public log, live",
  witnesses: "Witness directory",
  implementations: "Implementations",
  conformance: "Conformance vectors",
  quickstart: "Quickstart (capsule-evidence)",
  "-- reference": { type: "separator", title: "Reference" },
  specifications: "Specifications",
  glossary: "Glossary",
  "-- project": { type: "separator", title: "Project" },
  governance: "Governance",
  "post-quantum": "Post-quantum position",
  // "/ip" becomes /docs/ip, which nginx.conf redirects to the root /ip page
  ip: { title: "Patent posture", href: "/ip" },
};
