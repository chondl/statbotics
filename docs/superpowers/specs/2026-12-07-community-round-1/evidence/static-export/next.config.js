/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: false,
  output: "export",
  images: { unoptimized: true },
  env: {
    PROD: process.env.PROD || "false",
    BACKEND_URL: process.env.BACKEND_URL || "",
    BUCKET_URL: process.env.BUCKET_URL || "",
  },
};
module.exports = nextConfig;
