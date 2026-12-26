/**
 * The landing feature (BG-76): the app's front door. Its hero is the game's own board,
 * read-only, replaying a recorded match between two bots on a loop, moved by the game
 * room's animation queue; beside it, what the project is, three ways in, and the links to
 * the documentation and the repository. The page works with no server: the recording is a
 * file of the build, loaded after the first paint.
 *
 * @packageDocumentation
 */

export type { HeroFeel } from "./HeroPlayer";
export type { LandingLinks, LandingPageProps } from "./LandingPage";
export { LandingPage } from "./LandingPage";
export type { LoadRecording } from "./load-recording";
export { loadRecording } from "./load-recording";
