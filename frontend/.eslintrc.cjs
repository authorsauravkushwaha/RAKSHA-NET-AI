/**
 * Frontend linting is a *blocking* quality gate (audit item 98).
 *
 * The rule set is deliberately small but real: it catches broken control flow,
 * accidental debugger statements and hooks misuse. Type-aware linting is left to
 * `tsc -b` in the build so `npm run lint` stays fast in CI.
 */
module.exports = {
  root: true,
  env: { browser: true, es2022: true },
  parser: '@typescript-eslint/parser',
  parserOptions: { ecmaVersion: 2022, sourceType: 'module', ecmaFeatures: { jsx: true } },
  plugins: ['@typescript-eslint', 'react-hooks'],
  extends: ['eslint:recommended'],
  settings: { react: { version: 'detect' } },
  ignorePatterns: ['dist', 'node_modules', 'vite.config.ts', '*.cjs'],
  rules: {
    'no-debugger': 'error',
    'no-duplicate-case': 'error',
    'no-unreachable': 'error',
    'no-constant-condition': ['error', { checkLoops: false }],
    'no-empty': ['error', { allowEmptyCatch: true }],
    'react-hooks/rules-of-hooks': 'error',
    // TypeScript itself reports undefined identifiers and unused values.
    'no-undef': 'off',
    'no-unused-vars': 'off',
  },
};
