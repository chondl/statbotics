// The cache's bound (the design, "The API Worker and the row store"; cache.ts): the oldest
// publish number an isolate uses without waiting for a new one, and so the most a cached
// answer outlasts a publish's commit. A module of its own, importing nothing, so the
// synthetic test's runner, which runs in Node, judges by the API Worker's own value.
export const IN_FORCE_MAX_AGE_MS = 30_000;
