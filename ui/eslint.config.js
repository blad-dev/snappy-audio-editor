import js from "@eslint/js";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist/", "node_modules/", "src/shared/contracts.ts"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**"],
    rules: {
      // https://crbug.com/v8/11558: Chromium 90 (Qt 6.2) makes the call with wrong arguments, and build.mjs leaves "?." as it is.
      "no-restricted-syntax": ["error", { selector: "ChainExpression CallExpression > SpreadElement", message: "no ?. in a call with spread arguments" }],
    },
  },
  { languageOptions: { globals: { window: "readonly", document: "readonly", performance: "readonly", console: "readonly" } } },
);
