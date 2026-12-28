import { resolve } from "node:path";

// What the two specs of the shareable clips share (BG-89): where the runner
// (`scripts/clip.ts`) says its clip is, and where the pictures go. The specs only take
// pictures and record the player; the layout is Pillow's, in `backend/ai/scripts/compose_clip.py`.

/** The clip's folder under `frontend/clips/`, which the runner passes in the environment. */
export function clipFolder(): string {
  const folder = process.env.CLIP_DIR;
  if (folder === undefined || folder === "") {
    throw new Error("CLIP_DIR names the clip's folder: run `make clip`.");
  }
  return resolve(folder);
}

/** The board pictures' folder, inside the clip's. */
export function boardsFolder(): string {
  return resolve(clipFolder(), "boards");
}

/** The clip's name, for its video's file name. */
export function clipName(): string {
  return process.env.CLIP_NAME ?? "clip";
}
