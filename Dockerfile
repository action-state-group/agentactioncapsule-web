# Docs (/docs/): built from docs-site/ with Nextra, its repository pages pulled at the commits pinned
# in docs-site/docs-sources.json. Needs network access to codeload.github.com at build time.
FROM node:22-bookworm-slim AS docs
WORKDIR /src/docs-site
COPY docs-site/package.json docs-site/package-lock.json ./
RUN npm ci --no-audit --no-fund
# data/ holds the Datatracker snapshot, specifications and witness directory the docs tables read
COPY data/ /src/data/
# the verifier page is served from docs/ as it is; the docs build reads it for its markdown twin
COPY docs/verify-a-capsule.html /src/docs/verify-a-capsule.html
COPY docs-site/ ./
RUN npm run build && node scripts/check-site.mjs --no-git

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html ip.html 404.html robots.txt sitemap.xml /usr/share/nginx/html/
COPY favicon.ico favicon-32.png apple-touch-icon.png icon-192.png og-image.png /usr/share/nginx/html/
# The docs, then the in-page bundle verifier and its vendored JS, served byte-identical beside them
# (its Content-Security-Policy blocks every connection, so it stays outside the Next build)
COPY --from=docs /src/docs-site/out/ /usr/share/nginx/html/docs/
COPY docs/verify-a-capsule.html /usr/share/nginx/html/docs/
COPY docs/vendor/ /usr/share/nginx/html/docs/vendor/
# llms.txt and llms-full.txt are build outputs; served at the site root as well as under /docs/
COPY --from=docs /src/docs-site/out/llms.txt /src/docs-site/out/llms-full.txt /usr/share/nginx/html/
COPY talks/ /usr/share/nginx/html/talks/
COPY extensions/ /usr/share/nginx/html/extensions/
COPY profiles/ /usr/share/nginx/html/profiles/
# JSON Schemas served at their $id; bytes pinned in data/schemas-pin.json, checked by tools/check_schemas.py
COPY schemas/ /usr/share/nginx/html/schemas/
# The receipt / other half / verify figure
COPY figures/ /usr/share/nginx/html/figures/
RUN chmod -R a+rX /usr/share/nginx/html
EXPOSE 8080
