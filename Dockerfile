# Docs (/docs/): built from docs-site/ with Nextra, its repository pages pulled at the commits pinned
# in docs-site/docs-sources.json. Needs network access to codeload.github.com at build time.
FROM node:22-bookworm-slim AS docs
WORKDIR /src/docs-site
COPY docs-site/package.json docs-site/package-lock.json ./
RUN npm ci --no-audit --no-fund
# data/ holds the Datatracker snapshot, specifications and witness directory the docs tables read
COPY data/ /src/data/
# pages served outside the docs build: the docs build reads them for their markdown twin and
# sitemap entry (their rel=canonical); fragments/ holds the site-wide banner, which the docs build
# renders and checks on every one of these pages and on 404.html
COPY docs/verify-a-capsule.html /src/docs/verify-a-capsule.html
COPY index.html how-it-works.html why.html attacks.html specs.html nist-agent-identity.html ip.html 404.html /src/
COPY extensions/ /src/extensions/
COPY profiles/ /src/profiles/
COPY fragments/ /src/fragments/
COPY docs-site/ ./
# Stamp the newest published capsulectl release into the pages that install it (before the build,
# which makes their .md twins from them). The ADD changes when a release publishes, so a cached layer cannot keep an old one.
ARG CAPSULE_EVIDENCE=https://github.com/action-state-group/capsule-evidence
ADD ${CAPSULE_EVIDENCE}/releases.atom /tmp/capsulectl-releases.atom
COPY tools/stamp_capsulectl.mjs /src/tools/
RUN CAPSULE_EVIDENCE=${CAPSULE_EVIDENCE} node /src/tools/stamp_capsulectl.mjs /src/index.html /src/docs/verify-a-capsule.html
RUN npm run build && node scripts/check-site.mjs --no-git

FROM nginx:alpine AS served
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html how-it-works.html why.html attacks.html specs.html nist-agent-identity.html ip.html 404.html robots.txt /usr/share/nginx/html/
# the home page again, with the capsulectl release the build stamped into it
COPY --from=docs /src/index.html /usr/share/nginx/html/index.html
COPY favicon.ico favicon-32.png apple-touch-icon.png icon-192.png og-image.png mark.svg mark-dark.svg /usr/share/nginx/html/
# Self-hosted fonts (SIL OFL 1.1, licenses beside them and in NOTICE): no font request leaves the site.
COPY fonts/ /usr/share/nginx/html/fonts/
# The docs, then the in-page bundle verifier beside them (the build stamps its capsulectl version) and
# its vendored JS, served byte-identical
# (its Content-Security-Policy blocks every connection, so it stays outside the Next build)
COPY --from=docs /src/docs-site/out/ /usr/share/nginx/html/docs/
COPY docs/verify-a-capsule.html /usr/share/nginx/html/docs/
# the same page with the capsulectl release the build stamped into it
COPY --from=docs /src/docs/verify-a-capsule.html /usr/share/nginx/html/docs/verify-a-capsule.html
COPY docs/vendor/ /usr/share/nginx/html/docs/vendor/
# The site's own pages' markdown twins (/index.md, /why.md, ...), made by the docs build
COPY --from=docs /src/docs-site/out/_site/ /usr/share/nginx/html/
# llms.txt, llms-full.txt and sitemap.xml are build outputs, served at the site root (and the llms
# files under /docs/ too)
COPY --from=docs /src/docs-site/out/llms.txt /src/docs-site/out/llms-full.txt /src/docs-site/out/sitemap.xml /usr/share/nginx/html/
COPY talks/ /usr/share/nginx/html/talks/
COPY extensions/ /usr/share/nginx/html/extensions/
COPY profiles/ /usr/share/nginx/html/profiles/
# JSON Schemas served at their $id; bytes pinned in data/schemas-pin.json, checked by tools/check_schemas.py
COPY schemas/ /usr/share/nginx/html/schemas/
COPY ucp/ /usr/share/nginx/html/ucp/
COPY acp/ /usr/share/nginx/html/acp/
# The figures the site's pages show
COPY figures/ /usr/share/nginx/html/figures/
RUN chmod -R a+rX /usr/share/nginx/html
EXPOSE 8080

# The Google tag, in one place: stamped into every served HTML page of the tree above, then checked
# (tools/google_tag.mjs, which also holds the short list of pages kept untagged, each with its reason).
FROM node:22-bookworm-slim AS tagged
COPY --from=served /usr/share/nginx/html/ /site/
COPY tools/google_tag.mjs /tools/
RUN node /tools/google_tag.mjs stamp /site && node /tools/google_tag.mjs check /site

# The served image again, with the tagged pages over its web root: everything else it holds is kept.
FROM served
COPY --from=tagged /site/ /usr/share/nginx/html/
RUN chmod -R a+rX /usr/share/nginx/html
