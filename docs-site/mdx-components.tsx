import { useMDXComponents as getThemeComponents } from "nextra-theme-docs";
import type { MDXComponents } from "mdx/types";
import type { ComponentProps } from "react";

const themeComponents = getThemeComponents();
const ThemeA = themeComponents.a as (props: ComponentProps<"a">) => React.ReactNode;

// Links in page sources are site-absolute ("/docs/capsule", "/ip", "/"). The theme's link would
// prefix the docs basePath to every "/" path, so those render as plain anchors; relative and
// external links keep the theme's handling.
function A(props: ComponentProps<"a">) {
  if (typeof props.href === "string" && props.href.startsWith("/") && !props.href.startsWith("//")) {
    return <a {...props} className={[props.className, "site-link"].filter(Boolean).join(" ")} />;
  }
  return <ThemeA {...props} />;
}

export function useMDXComponents(components: MDXComponents): MDXComponents {
  return {
    ...themeComponents,
    a: A,
    ...components,
  };
}
