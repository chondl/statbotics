"use client";

import React, { useEffect, useState } from "react";

import ContentDrawn from "../../components/ContentDrawn";

// `drawn`: the "not found" is the page's content once shown (ContentDrawn, in the draw
// that shows it); a page that renders its own ContentDrawn, or cannot tell "not found"
// from loading, leaves it unset.
const NotFound = ({ type, drawn = false }: { type: string; drawn?: boolean }) => {
  // wait one second before rendering
  // this is so that the not found page doesn't flash

  const [render, setRender] = useState(false);

  useEffect(() => {
    setTimeout(() => {
      setRender(true);
    }, 1500);
  }, []);

  if (!render) {
    return <div className="flex-grow" />;
  }

  return (
    <div className="w-full flex-grow flex flex-col justify-center items-center gap-2">
      <div className="text-xl lg:text-2xl">{type} not found</div>
      {drawn && <ContentDrawn />}
    </div>
  );
};

export default NotFound;
