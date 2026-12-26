/**
 * Makes generated Query options usable with `queryClient.query` and `useQuery`. Hey API
 * types their `queryFn` as optional and possibly `undefined`, which those methods refuse
 * under `exactOptionalPropertyTypes`; the generated code is never edited, so this keeps
 * the generated key (with its data type) and the generated function, the function no
 * longer optional.
 *
 * @param options - Options from `generated/@tanstack/react-query.gen.ts`, such as
 *   `loadMatchOptions({ client, path })`.
 * @returns The same key and function.
 * @throws TypeError when the options have no query function, which generated options
 *   always have.
 */
export function definedQueryOptions<TKey, TFn>(options: {
  readonly queryKey: TKey;
  readonly queryFn?: TFn | undefined;
}): { readonly queryKey: TKey; readonly queryFn: TFn } {
  const { queryKey, queryFn } = options;
  if (queryFn === undefined) {
    throw new TypeError("Query options without a query function.");
  }
  return { queryKey, queryFn };
}

/**
 * How long, in milliseconds, what a route's loader asked for counts as fresh (BG-77): the
 * loader starts a request while the page's chunk downloads, and the page that mounts
 * after it takes the answer instead of asking again. Short, so that a later visit asks.
 */
export const PREFETCH_GRACE_MS = 5_000;
