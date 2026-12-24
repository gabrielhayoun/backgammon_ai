import { createContext } from "react";

import type { ThemeV1 } from "../../domain/theme";

/**
 * The theme of the nearest {@link ThemeProvider}, for what CSS variables cannot carry,
 * such as the checker marker shapes. `undefined` outside a provider.
 */
export const ThemeContext = createContext<ThemeV1 | undefined>(undefined);
