/** @type {import('next').NextConfig} */
// The site is a static export (`yarn export`, run with NODE_ENV=production): plain
// files hosted by Cloudflare. A static export has no redirects, rewrites or
// headers here; they live in public/_redirects and public/_headers.
const nextConfig = {
  reactStrictMode: false,
  output: "export",
  images: { unoptimized: true },
  env: {
    PROD: process.env.PROD || "false",
    // Build settings (inlined at build time). When unset, constants.tsx falls
    // back to its defaults.
    BACKEND_URL: process.env.BACKEND_URL || "",
    BUCKET_URL: process.env.BUCKET_URL || "",
  },
};

module.exports = nextConfig;
