import type { BackgroundImageUrls } from "../../domain/theme";
import feltUrl from "./textures/felt.svg";
import walnutUrl from "./textures/walnut.svg";

/**
 * Where the app serves each built-in texture of an `image` background. The textures are
 * translucent and tile seamlessly, so the theme's background colour tints them.
 */
export const BACKGROUND_IMAGE_URLS: BackgroundImageUrls = Object.freeze({
  felt: feltUrl,
  walnut: walnutUrl,
});
