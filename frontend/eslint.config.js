import globals from "globals";

export default [
  {
    files: ["src/**/*.js"],
    languageOptions: { globals: globals.browser },
    rules: { "no-undef": "error", "no-import-assign": "error", "no-const-assign": "error", "no-redeclare": "error" },
  },
];
