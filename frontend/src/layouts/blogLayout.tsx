import React from "react";

import ContentDrawn from "../components/ContentDrawn";

const PageLayout = ({
  title,
  lead,
  children,
}: {
  title: string;
  lead: string;
  children: React.ReactNode;
}) => {
  return (
    <div className="w-4/5 mx-auto">
      {/* A page of text: its content is drawn with the page. */}
      <ContentDrawn />
      <div className="w-full h-full py-4 md:pt-8 pb-16 prose prose-slate max-w-none">
        <h2 className="w-full text-center">{title}</h2>
        <p className="lead">{lead}</p>
        {children}
      </div>
    </div>
  );
};

export default PageLayout;
