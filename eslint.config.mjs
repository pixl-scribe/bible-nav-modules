import eslint from '@eslint/js';
import tseslint from 'typescript-eslint';
import prettierConfig from 'eslint-config-prettier';
import prettierPlugin from 'eslint-plugin-prettier';

export default tseslint.config(
  // The Python tools' virtual environment (git-ignored) holds pip, whose
  // vendored JavaScript isn't ours to lint.
  { ignores: ['tools/venv/'] },
  eslint.configs.recommended,
  ...tseslint.configs.recommended,
  {
    plugins: {
      prettier: prettierPlugin,
    },
    rules: {
      'prettier/prettier': 'error', // Report prettier issues as errors
    },
  },
  prettierConfig // Must be last to override other configs
);
