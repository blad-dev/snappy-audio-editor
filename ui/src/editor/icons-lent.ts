// What build.mjs puts in the place of icons.ts where editor-core.js is there first: its icons, which are 6 KB (P12).
import type * as icons from "./icons";

export type { IconName } from "./icons";
export const { icon, svgIcon } = (window as unknown as { __snappyIcons: typeof icons }).__snappyIcons;
