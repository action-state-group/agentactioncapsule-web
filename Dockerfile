FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html ip.html 404.html robots.txt sitemap.xml llms.txt /usr/share/nginx/html/
COPY favicon.ico favicon-32.png apple-touch-icon.png icon-192.png og-image.png /usr/share/nginx/html/
COPY docs/ /usr/share/nginx/html/docs/
COPY talks/ /usr/share/nginx/html/talks/
COPY extensions/ /usr/share/nginx/html/extensions/
COPY profiles/ /usr/share/nginx/html/profiles/
# JSON Schemas served at their $id; bytes pinned in data/schemas-pin.json, checked by tools/check_schemas.py
COPY schemas/ /usr/share/nginx/html/schemas/
# The receipt / other half / verify figure; actionstate.ai carries a byte-identical copy
COPY figures/ /usr/share/nginx/html/figures/
RUN chmod -R a+rX /usr/share/nginx/html
EXPOSE 8080
