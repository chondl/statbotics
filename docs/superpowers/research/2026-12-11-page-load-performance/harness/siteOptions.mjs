// How the contained page-load measurement (contained.mjs) serves both builds' exports: with
// the fake site's content encoding on (frontend/tests/pages/fakeSite.mjs, `compress`), as the
// real site sends scripts and pages compressed. Uncompressed, a script's added bytes cost the
// `phone` profile's throttled download several times what they cost a visitor.
// frontend/tests/fakeSiteEncoding.test.mjs holds it.
export const SITE_OPTIONS = { compress: true };
