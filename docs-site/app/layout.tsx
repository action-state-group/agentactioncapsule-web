import type { Metadata } from "next";
import { Footer, Layout, Navbar } from "nextra-theme-docs";
import { Head } from "nextra/components";
import { getPageMap } from "nextra/page-map";
import "nextra-theme-docs/style.css";
import "./styles.css";
import site from "../site.config.json";
import bannerRaw from "../../fragments/site-banner.html";

export const metadata: Metadata = {
  metadataBase: new URL(site.origin),
  title: {
    default: site.defaultTitle,
    template: site.titleTemplate,
  },
  description: site.description,
  icons: { icon: "/favicon.ico", apple: "/apple-touch-icon.png" },
};

// Plain <a>, not next/link: these leave the docs basePath (the standard page is "/").
const logo = (
  <a className="site-brand" href="/">
    <span className="site-glyph" aria-hidden="true" />
    {site.name}
  </a>
);

const navbar = (
  <Navbar logo={logo} logoLink={false} projectLink={site.projectLink}>
    {site.navLinks.map((l) => (
      <a key={l.href} className="site-navlink" href={l.href}>
        {l.title}
      </a>
    ))}
  </Navbar>
);

// The site-wide banner, from its one copy (../../fragments/site-banner.html), which
// tools/build_docs.py also splices into every page outside the docs; check-site keeps them in step.
const bannerHtml = bannerRaw.replace(/^(?:<!--[\s\S]*?-->\s*)+/, "");
const banner = <div className="site-banner-slot" dangerouslySetInnerHTML={{ __html: bannerHtml }} />;

const footer = (
  <Footer>
    <div className="site-footer">
      <p>{site.footer.blurb}</p>
      <p className="site-footer-links">
        {site.footer.links.map((l) => (
          <a key={l.href} href={l.href}>
            {l.title}
          </a>
        ))}
      </p>
      <p className="site-footer-note">{site.footer.license}</p>
    </div>
  </Footer>
);

export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" dir="ltr" suppressHydrationWarning>
      <Head
        color={{
          hue: site.accentHue,
          saturation: site.accentSaturation,
        }}
      />
      <body>
        <Layout
          banner={banner}
          navbar={navbar}
          footer={footer}
          pageMap={await getPageMap()}
          docsRepositoryBase={site.docsRepositoryBase}
          editLink="Edit this page on GitHub"
          feedback={{ content: null }}
          sidebar={{ defaultMenuCollapseLevel: 1 }}
        >
          {children}
        </Layout>
      </body>
    </html>
  );
}
