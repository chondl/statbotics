/** @type {import('next').NextConfig} */
// The site is a static export (`yarn export`, run with NODE_ENV=production): plain
// files hosted by Cloudflare. A static export has no redirects, rewrites or
// headers here; they live in public/_redirects and public/_headers.
//
// Build settings, inlined at build time through `env` (src/constants.tsx exports them).
// The export refuses to build, naming each one, when a setting is missing or invalid
// (requirements F5.4); `make ship` gives all six. Outside the export (`yarn dev`, lint)
// the local values below stand in, and no error report is sent (SENTRY_DSN empty).
const SETTINGS = {
  PROD: { valid: (v) => v === "True" || v === "False", local: "False" },
  BACKEND_URL: { valid: (v) => /^https?:\/\/\S+$/.test(v), local: "http://127.0.0.1:8000/v3/site" },
  BUCKET_URL: {
    valid: (v) => /^https?:\/\/\S+$/.test(v),
    local: "https://data-statbotics.popcornpenguins.com",
  },
  RELEASE_COMMIT: { valid: (v) => /^[0-9a-f]{40}$/.test(v), local: "0".repeat(40) },
  // The pages project's address for error reports.
  SENTRY_DSN: { valid: (v) => /^https?:\/\/[^@\s]+@\S+\/\d+$/.test(v), local: "" },
  // The share of browsers that send error reports, from 0 to 1 (requirements F13.6).
  SENTRY_REPORT_SHARE: {
    valid: (v) => /^(0(\.\d+)?|1(\.0+)?)$/.test(v),
    local: "0",
  },
};

function buildSettings() {
  const production = process.env.NODE_ENV === "production";
  const env = {};
  const problems = [];
  for (const [name, { valid, local }] of Object.entries(SETTINGS)) {
    const value = process.env[name];
    if (!production) env[name] = value === undefined || value === "" ? local : value;
    else if (value === undefined || value === "") problems.push(`missing setting: ${name}`);
    else if (!valid(value)) problems.push(`invalid setting: ${name}`);
    else env[name] = value;
  }
  if (problems.length) {
    console.error(problems.join("\n"));
    throw new Error(`the export needs its settings: ${problems.join(", ")}`);
  }
  return env;
}

const nextConfig = {
  reactStrictMode: false,
  output: "export",
  images: { unoptimized: true },
  env: buildSettings(),
};

module.exports = nextConfig;
