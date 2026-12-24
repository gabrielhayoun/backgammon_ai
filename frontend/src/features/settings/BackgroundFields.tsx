import {
  BACKGROUND_IMAGES,
  BACKGROUND_KINDS,
  BACKGROUND_PATTERNS,
  type BackgroundKind,
  fieldOf,
  GRADIENT_STOP_COUNT,
  isBackgroundKind,
  type ThemeBackground,
  type ThemeDraft,
  type ThemeDraftAction,
} from "../../domain/theme";
import { ColorField } from "./ColorField";
import { SelectInput, TextInput } from "./FormFields";
import { buttonClass } from "./styles";
import { BACKGROUND_KIND_NAMES, PATTERN_NAMES, TEXTURE_NAMES } from "./token-labels";

/** Props of {@link BackgroundFields}. */
export interface BackgroundFieldsProps {
  readonly draft: ThemeDraft;
  readonly onAction: (action: ThemeDraftAction) => void;
}

const KIND_OPTIONS = BACKGROUND_KINDS.map((kind) => ({
  value: kind,
  name: BACKGROUND_KIND_NAMES[kind],
}));
const PATTERN_OPTIONS = BACKGROUND_PATTERNS.map((pattern) => ({
  value: pattern,
  name: PATTERN_NAMES[pattern],
}));
const TEXTURE_OPTIONS = BACKGROUND_IMAGES.map((image) => ({
  value: image,
  name: TEXTURE_NAMES[image],
}));

function backgroundKindOf(value: string): BackgroundKind | undefined {
  return isBackgroundKind(value) ? value : undefined;
}

function KindFields({ draft, onAction }: BackgroundFieldsProps) {
  const background: ThemeBackground = draft.theme.background;
  const colorField = (label: string, key: "color" | "ink", value: string) => (
    <ColorField
      label={label}
      value={value}
      field={fieldOf(draft, ["background", key])}
      onChange={(text) => {
        onAction({ type: "edit", path: ["background", key], text });
      }}
    />
  );
  switch (background.kind) {
    case "solid":
      return colorField("Background colour", "color", background.color);
    case "image":
      return (
        <>
          <SelectInput
            label="Texture"
            value={background.image}
            options={TEXTURE_OPTIONS}
            onChange={(text) => {
              onAction({ type: "edit", path: ["background", "image"], text });
            }}
          />
          {colorField("Texture tint", "color", background.color)}
        </>
      );
    case "pattern":
      return (
        <>
          <SelectInput
            label="Pattern"
            value={background.pattern}
            options={PATTERN_OPTIONS}
            onChange={(text) => {
              onAction({ type: "edit", path: ["background", "pattern"], text });
            }}
          />
          {colorField("Pattern base colour", "color", background.color)}
          {colorField("Pattern ink", "ink", background.ink)}
          <TextInput
            label="Pattern size"
            value={String(background.size)}
            field={fieldOf(draft, ["background", "size"])}
            inputMode="numeric"
            className="w-24"
            onChange={(text) => {
              onAction({ type: "edit", path: ["background", "size"], text });
            }}
          />
        </>
      );
    case "gradient":
      return (
        <>
          <TextInput
            label="Gradient angle"
            value={String(background.angle)}
            field={fieldOf(draft, ["background", "angle"])}
            inputMode="numeric"
            className="w-24"
            onChange={(text) => {
              onAction({ type: "edit", path: ["background", "angle"], text });
            }}
          />
          {background.stops.map((stop, index) => (
            // The stops are a list of colours with no identity: the index is the key.
            <div key={index} className="flex items-end gap-2">
              <ColorField
                label={`Gradient colour ${String(index + 1)}`}
                value={stop}
                field={fieldOf(draft, ["background", "stops", index])}
                onChange={(text) => {
                  onAction({
                    type: "edit",
                    path: ["background", "stops", index],
                    text,
                  });
                }}
              />
              <button
                type="button"
                className={buttonClass(false)}
                disabled={background.stops.length <= GRADIENT_STOP_COUNT.min}
                onClick={() => {
                  onAction({ type: "remove-stop", index });
                }}
              >
                Remove gradient colour {index + 1}
              </button>
            </div>
          ))}
          <button
            type="button"
            className={`${buttonClass(false)} justify-self-start`}
            disabled={background.stops.length >= GRADIENT_STOP_COUNT.max}
            onClick={() => {
              onAction({ type: "add-stop" });
            }}
          >
            Add a gradient colour
          </button>
        </>
      );
  }
}

/**
 * The page background: its kind (solid, gradient, pattern or texture), and the fields of
 * that kind (ADR-008). Textures and patterns are chosen by name: nothing free-form, no
 * URL and no CSS, can enter a theme.
 */
export function BackgroundFields({ draft, onAction }: BackgroundFieldsProps) {
  return (
    <fieldset className="grid gap-3 rounded-xl border border-ui-border p-3">
      <legend className="px-1 font-semibold">Page background</legend>
      <SelectInput
        label="Background kind"
        value={draft.theme.background.kind}
        options={KIND_OPTIONS}
        onChange={(value) => {
          const kind = backgroundKindOf(value);
          if (kind !== undefined) {
            onAction({ type: "set-background-kind", kind });
          }
        }}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <KindFields draft={draft} onAction={onAction} />
      </div>
    </fieldset>
  );
}
