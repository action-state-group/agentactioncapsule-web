// Sidebar order. The groups and titles are the ones the hand-built docs used (tools/build_docs.py TOC);
// Nothing is pulled into the sidebar: the drafts link to the Datatracker, specifications and notes to GitHub.
export default {
  index: "Overview",
  "-- walkthroughs": { type: "separator", title: "Walkthroughs" },
  "how-it-works": "A record, then a check",
  "how-it-composes": "How it composes",
  "a2a-ap2-example": "A2A + AP2 example",
  "case-study-mesh-llm": "Mesh-LLM",
  "-- check": { type: "separator", title: "Check and build" },
  "verify-a-capsule": { title: "Verify a capsule", href: "/docs/verify-a-capsule" },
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
  ip: { title: "Patent posture", href: "/ip" },
};
