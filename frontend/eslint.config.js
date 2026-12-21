import recommended from '@eslint/js';
import typescript from '@typescript-eslint/parser';
import hooks from 'eslint-plugin-react-hooks';
import globals from 'globals';

export default [{
  files: ['src/**/*.{ts,tsx}'],
  languageOptions: {
    parser: typescript,
    parserOptions: { ecmaFeatures: { jsx: true } },
    globals: globals.browser,
  },
  plugins: { 'react-hooks': hooks },
  rules: {
    ...recommended.configs.recommended.rules,
    'no-constant-condition': ['error', { checkLoops: false }],
    'no-empty': ['error', { allowEmptyCatch: true }],
    'react-hooks/rules-of-hooks': 'error',
    // TypeScript reports undefined and unused identifiers in the build.
    'no-undef': 'off',
    'no-unused-vars': 'off',
  },
}];
