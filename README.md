# agentactioncapsule-site

Static site for **agentactioncapsule.org** — the neutral IETF standard page for the Agent Action
Capsule profile, plus the HashiCorp-style concept/docs layer.

Self-contained HTML, served by nginx:alpine on port 8080. **No build step at deploy** — the docs
pages are pre-generated static files.

```
index.html              The standard landing (apex)
docs/index.html         The path: the problem, then four stories
docs/*.html             The stories, verify, implementations, reference and project pages
tools/build_docs.py     Docs generator (authoring-time only; emits docs/*.html)
Dockerfile, nginx.conf  nginx:alpine static container, port 8080
robots.txt, sitemap.xml
LICENSE, NOTICE         Apache-2.0
```

Neutral substrate: documents the open specification and the open-source implementations only;
no product or business content. The three neutral surfaces (this site,
`witness.agentactioncapsule.org`, `verify.agentactioncapsule.org`) share one visual system and a common
cross-site nav + footer.

**CPB moved out (2026-09-02):** Canonical Payload Binding is a separate spec with its own
registry and peers beyond the capsule; it no longer lives on this site. CPB pages live in
`scitt-payload-binding/site/`, deployed as the `cpb-site` Cloud Run service at
[canonicalpayloadbinding.org](https://canonicalpayloadbinding.org/). This site only redirects
`/cpb.html` and `/cpb` out to it (see `nginx.conf`); this site links to the CPB site like any other
registrant would, in the footer only.

## Run locally

```sh
docker build -t agentactioncapsule-site .
docker run --rm -p 8080:8080 agentactioncapsule-site
curl -I http://localhost:8080/            # 200
curl -I http://localhost:8080/docs/       # 200
curl -I http://localhost:8080/docs/glossary.html   # 200
```

## Editing the docs

Edit content in `tools/build_docs.py` (the `PAGES` dict + `INDEX_BODY`), then regenerate:

```sh
python3 tools/build_docs.py     # rewrites docs/*.html
```

The build also owns the **shared chrome** of the hand-written pages (home, explore, log, bilateral,
translation, witness-landing, the interop and extension pages, `/ip`): the header with its mobile
menu, the docs sidebar, prev/next and the footer. It rewrites only what sits between
`<!--chrome:NAME-->` markers, so edit those parts in `tools/build_docs.py` (`TOC`, `nav_html`,
`FOOTER`, `CHROME_CSS`), never in the page, or the next build will overwrite the edit. A new docs
page goes into `TOC` once, and its sidebar entry, prev/next neighbors and index card all follow.

## The in-page bundle verifier

`docs/verify-a-capsule.html` verifies an Evidence Bundle in the browser with strict `verifyBundle`.
The verifier is vendored, not loaded from a CDN: `docs/vendor/aac-bundle-verifier.js` is built from
the pinned `agent-action-capsule` release (`tools/vendor/package.json` and its lockfile), with its
version and SHA-256 in `docs/vendor/aac-bundle-verifier.json`. To update, change the pin, run
`tools/vendor_verifier.sh`, and commit the result; `tools/vendor_verifier.sh --check` (CI) fails if
the file differs from a fresh build. `docs/vendor/bundle-check.js` maps the result to the outcomes
the page shows (verified, failed, incomplete, cannot-check, and not-a-bundle, which is no verdict). Tests: `node --test tests/*.test.mjs` (Node 20 or later).

## Deploy to Cloud Run (gated — Steven only)

```sh
# from this directory:
gcloud run deploy agentactioncapsule-site \
  --project fluxxom \
  --region us-central1 \
  --source . \
  --allow-unauthenticated

# map the apex domain (already verified in fluxxom):
gcloud beta run domain-mappings create \
  --service agentactioncapsule-site \
  --domain agentactioncapsule.org \
  --region us-central1 \
  --project fluxxom
```

After the domain mapping, Google returns A/AAAA records (`rrdata`). Add those as **A** and **AAAA**
records for `agentactioncapsule.org` in Bluehost DNS (no www needed for the apex mapping). HTTPS
cert is auto-provisioned once DNS resolves.

> Repo-name note: the brief calls the public repo `agentactioncapsule-web`; this staging folder and
> the Cloud Run **service** are named `agentactioncapsule-site` (from the earlier Part-2 work). The
> service name and the GitHub repo name don't have to match — confirm the GitHub repo name at
> creation time.

## Standards status

`draft-mih-scitt-agent-action-capsule` is an **individual** IETF Internet-Draft — not WG-adopted,
not a standard. The SCITT substrate it builds on is now published: the SCITT Architecture is
**RFC 9943** and COSE Receipts are **RFC 9942** (both June 2026); RFC 9162 is also a published RFC.
(The COSE Merkle Tree Proofs wire format — `draft-ietf-cose-merkle-tree-proofs` — remains an
Internet-Draft.)

## License

Apache-2.0. See `LICENSE` and `NOTICE`.
