/**
 * Offers text to the player as a file to save, as the browser's "Save as" does: an object
 * URL for a `Blob`, a click on a link that is not on the page for long, and the URL let go
 * at once.
 *
 * @param filename - The name the file is saved under, such as `night.theme.json`.
 * @param text - The file's content.
 * @param type - The file's media type, such as `application/json`.
 */
export function downloadTextFile(filename: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  // Firefox ignores a click on a link that is not in the document.
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
