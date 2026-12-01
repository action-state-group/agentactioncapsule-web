// SPDX-License-Identifier: Apache-2.0
// The receipt / other half / verify section, from its one copy (../../fragments/receipt-other-half-verify.html),
// which tools/build_docs.py also splices into the home page. The page heading comes from the
// fragment's <h2>, so the docs page's table of contents keeps its entry.
import raw from "../../fragments/receipt-other-half-verify.html";

const body = raw.replace(/^(?:<!--[\s\S]*?-->\s*)+/, "");
const match = body.match(/^<h2 id="([^"]+)">([^<]*)<\/h2>\s*/);
if (!match) throw new Error("fragments/receipt-other-half-verify.html must start with its <h2 id>");
const h2 = match;

export const heading = h2[2];
export const headingId = h2[1];

export function ReceiptHalfVerify() {
  return <div className="fragment" dangerouslySetInnerHTML={{ __html: body.slice(h2[0].length) }} />;
}
