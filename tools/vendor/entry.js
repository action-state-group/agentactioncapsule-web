// The only exports the page uses: strict verifyBundle, the "no Ed25519 here" error, the reader the
// package's own bundle viewer uses (keeps number spelling), the category-coverage gate the verdict
// depends on, and the thumbprint that names an ML-DSA key.
export {
  verifyBundle,
  Ed25519UnavailableError,
  decodeFragment,
  categoryCoverageFails,
  CATEGORY_COVERAGE_PROPERTIES,
  coseKeyThumbprint,
} from "@action-state-group/agent-action-capsule";
