/* eslint-disable react/no-children-prop */
import "katex/dist/katex.min.css";
import rehypeKatex from "rehype-katex";
import remarkMath from "remark-math";

import React from "react";
import ReactMarkdown from "react-markdown";

// Markdown's paragraph around inline math, dropped: the math sits inside a paragraph of the
// page, where a <div> or a <p> is not allowed (the browser would close the page's paragraph,
// and the HTML would then differ from React's first render: a hydration error).
const Inline = ({ children }: { children?: React.ReactNode }) => <>{children}</>;

export const renderMath = (str: string) => {
  return (
    <span className="inline-block m-0 not-prose">
      <ReactMarkdown
        children={`$${str}$`}
        components={{ p: Inline }}
        remarkPlugins={[remarkMath]}
        rehypePlugins={[rehypeKatex]}
      />
    </span>
  );
};

export const renderMathBlock = (str: string) => {
  return (
    <ReactMarkdown
      className="w-full text-center"
      children={`$$${str}$$`}
      remarkPlugins={[remarkMath]}
      rehypePlugins={[rehypeKatex]}
    />
  );
};
