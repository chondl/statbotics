// Where the Overview tab draws the robot photo. Import-free, erasable TypeScript, tested by
// tests/teamPhoto.test.mjs.
//
// Wide (1024 px and over): the 300 by 250 box is always beside the text, from the first
// draw, so nothing moves when the photo arrives; it stays empty and white with no photo.
// Narrow: no box near the top; the photo is drawn after the last event's matches, only once
// its address is known and the match sections are drawn. A picture that failed to load
// shows nothing.

export type WidthClass = "wide" | "narrow";

export type TeamPhoto = {
  // The photo's address, null until it is known or when the team has none.
  address: string | null;
  // The picture at that address failed to load.
  failed: boolean;
};

export type PhotoLayout = {
  // "top": the box beside the text; "end": the box after the matches; null: no box.
  box: "top" | "end" | null;
  // Whether the picture is drawn in the box.
  picture: boolean;
};

export function teamPhotoLayout(
  width: WidthClass,
  photo: TeamPhoto,
  matchesDrawn: boolean
): PhotoLayout {
  const shown = photo.address !== null && !photo.failed;
  if (width === "wide") return { box: "top", picture: shown };
  return shown && matchesDrawn ? { box: "end", picture: true } : { box: null, picture: false };
}
