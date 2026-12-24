// What an intent read toward a team, event or match page loads before it reads
// (storage.tsx's startIntentRead, by a dynamic import): the store's companion reads for
// event files, and the event and match pages' first reads.
export { installSeasonFigures } from "./seasonFiguresReads";
export { readEventFile } from "./core/seasonFigures";
