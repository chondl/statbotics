// pages/404.tsx
import React, { useEffect } from "react";

import { useRouter } from "next/router";

import ContentDrawn from "../components/ContentDrawn";
import NotFound from "../pagesContent/shared/notFound";
import { oneWordTarget } from "../pagesContent/shared/notFoundTarget";

const NotFoundPage = () => {
  const router = useRouter();
  const target = oneWordTarget(router.asPath.split(/[?#]/)[0].split("/").filter(Boolean));

  useEffect(() => {
    if (target) router.replace(target);
  }, [target, router]);

  return (
    <>
      <ContentDrawn />
      <NotFound type="Page" />
    </>
  );
};

export default NotFoundPage;
