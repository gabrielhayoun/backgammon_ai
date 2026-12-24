import {
  COLOR_TOKEN_GROUPS,
  COLOR_TOKENS,
  fieldOf,
  MARKER_SHAPES,
  type ThemeDraft,
  type ThemeDraftAction,
} from "../../domain/theme";
import { ColorField } from "./ColorField";
import { SelectInput } from "./FormFields";
import { GROUP_TITLES, MARKER_NAMES, TOKEN_LABELS } from "./token-labels";

/** Props of {@link TokenGroups}. */
export interface TokenGroupsProps {
  readonly draft: ThemeDraft;
  readonly onAction: (action: ThemeDraftAction) => void;
}

const SIDES = ["white", "black"] as const;

const MARKER_OPTIONS = MARKER_SHAPES.map((shape) => ({
  value: shape,
  name: MARKER_NAMES[shape],
}));

/**
 * The colour tokens, one fieldset per group (UI chrome, board, points, checkers, dice and
 * cube): a hex field and a picker for each token, and the marker shape of each side in
 * the checkers group. Every edit goes to the draft's reducer.
 */
export function TokenGroups({ draft, onAction }: TokenGroupsProps) {
  return (
    <>
      {COLOR_TOKEN_GROUPS.map((group) => (
        <fieldset
          key={group}
          className="grid gap-3 rounded-xl border border-ui-border p-3"
        >
          <legend className="px-1 font-semibold">{GROUP_TITLES[group]}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {COLOR_TOKENS.filter((token) => token.group === group).map((token) => (
              <ColorField
                key={token.id}
                label={TOKEN_LABELS[token.id]}
                value={token.read(draft.theme)}
                field={fieldOf(draft, token.id.split("."))}
                onChange={(text) => {
                  onAction({ type: "edit", path: token.id.split("."), text });
                }}
              />
            ))}
            {group === "checkers"
              ? SIDES.map((side) => (
                  <SelectInput
                    key={side}
                    label={`${side === "white" ? "White" : "Black"} checker marker shape`}
                    value={draft.theme.checkers[side].marker.shape}
                    options={MARKER_OPTIONS}
                    onChange={(text) => {
                      onAction({
                        type: "edit",
                        path: ["checkers", side, "marker", "shape"],
                        text,
                      });
                    }}
                  />
                ))
              : null}
          </div>
        </fieldset>
      ))}
    </>
  );
}
