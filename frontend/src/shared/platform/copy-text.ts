/**
 * Copies text to the clipboard.
 *
 * @param text - What to copy.
 * @returns `true` when the browser copied it; `false` when it has no clipboard, or the
 *   player or the page's permissions refused.
 */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // No clipboard (an insecure page) or a refusal: the caller offers another way.
    return false;
  }
}
