import type { Metadata } from "next";
import { generateStaticParamsFor, importPage } from "nextra/pages";
import { useMDXComponents as getMDXComponents } from "../../mdx-components";
import site from "../../site.config.json";

export const generateStaticParams = generateStaticParamsFor("mdxPath");

export async function generateMetadata(props: {
  params: Promise<{ mdxPath?: string[] }>;
}): Promise<Metadata> {
  const params = await props.params;
  const { metadata } = await importPage(params.mdxPath);

  if (!params.mdxPath?.length) {
    return {
      ...metadata,
      title: { absolute: site.defaultTitle },
    };
  }

  return metadata;
}

const Wrapper = getMDXComponents({}).wrapper!;

export default async function Page(props: {
  params: Promise<{ mdxPath?: string[] }>;
}) {
  const params = await props.params;
  const { default: MDXContent, toc, metadata, sourceCode } = await importPage(
    params.mdxPath,
  );

  return (
    // A page pulled from another repository names its own edit location (front matter editUrl);
    // the theme links any filePath that is a URL as it is.
    <Wrapper toc={toc} metadata={(metadata as { editUrl?: string }).editUrl ? { ...metadata, filePath: (metadata as { editUrl?: string }).editUrl } : metadata} sourceCode={sourceCode}>
      <MDXContent {...props} params={params} />
    </Wrapper>
  );
}
