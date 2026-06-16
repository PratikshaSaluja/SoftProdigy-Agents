import eslint from '@eslint/js';
import angular from 'angular-eslint';
import jsdoc from 'eslint-plugin-jsdoc';
import perfectionist from 'eslint-plugin-perfectionist';
import unusedImports from 'eslint-plugin-unused-imports';
import { defineConfig, globalIgnores } from 'eslint/config';
import globals from 'globals';
import tseslint from 'typescript-eslint';

export default defineConfig(
  // Global ignores
  globalIgnores(['.angular/', 'dist/']),

  // Base configs
  eslint.configs.recommended,

  // Unused imports
  {
    plugins: {
      'unused-imports': unusedImports,
    },
    rules: {
      'unused-imports/no-unused-imports': 'error',
      'unused-imports/no-unused-vars': [
        'warn',
        {
          vars: 'all',
          varsIgnorePattern: '^_',
          args: 'after-used',
          argsIgnorePattern: '^_',
        },
      ],
    },
  },

  // Perfectionist
  {
    plugins: {
      perfectionist: perfectionist,
    },
    rules: {
      'perfectionist/sort-imports': [
        'error',
        {
          customGroups: [
            {
              groupName: 'angular',
              elementNamePattern: '@angular',
            },
            {
              groupName: 'core',
              elementNamePattern: '@/core',
            },
          ],
          groups: [
            'type-import',
            'value-builtin',
            'angular',
            'value-external',
            'core',
            'type-internal',
            'value-internal',
            ['type-parent', 'type-sibling', 'type-index'],
            ['value-parent', 'value-sibling', 'value-index'],
            'ts-equals-import',
            'unknown',
          ],
          newlinesBetween: 0,
          tsconfig: {
            rootDir: '.',
          },
        },
      ],
    },
  },

  // Typescript
  {
    files: ['**/*.ts'],
    extends: [
      tseslint.configs.recommended,
      tseslint.configs.stylistic,
      angular.configs.tsRecommended,
      jsdoc.configs['flat/contents-typescript'],
      jsdoc.configs['flat/logical-typescript'],
      jsdoc.configs['flat/stylistic-typescript'],
    ],
    languageOptions: {
      globals: {
        ...globals.node,
        ...globals.browser,
      },
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    processor: angular.processInlineTemplates,
    rules: {
      // Turn off no-unused-vars as it conflicts with unused-imports
      '@typescript-eslint/no-unused-vars': 'off',

      // TypeScript (workspace Angular-Rules.mdc)
      '@typescript-eslint/no-explicit-any': 'error',

      // Prefer "type" over "interface" for type definitions
      '@typescript-eslint/consistent-type-definitions': ['warn', 'type'],

      // Angular
      '@angular-eslint/component-selector': [
        'error',
        {
          type: ['element', 'attribute'],
          prefix: '',
          style: 'kebab-case',
        },
      ],
      '@angular-eslint/directive-selector': [
        'error',
        {
          type: 'attribute',
          prefix: '',
          style: 'camelCase',
        },
      ],
      '@angular-eslint/component-class-suffix': 'off',
      '@angular-eslint/directive-class-suffix': 'off',
      '@angular-eslint/no-input-rename': 'off',

      // Standalone, DI, change detection, host bindings (.cursor/rules/Angular-Rules.mdc)
      '@angular-eslint/prefer-standalone': 'error',
      '@angular-eslint/prefer-inject': 'error',
      '@angular-eslint/prefer-on-push-component-change-detection': 'error',
      '@angular-eslint/prefer-host-metadata-property': 'error',

      // Prefer input()/output() and class-field APIs over decorator metadata
      '@angular-eslint/no-inputs-metadata-property': 'error',
      '@angular-eslint/no-outputs-metadata-property': 'error',
      '@angular-eslint/prefer-signals': 'error',
      '@angular-eslint/prefer-output-emitter-ref': 'error',
      '@angular-eslint/prefer-output-readonly': 'error',
    },
  },

  // HTML
  {
    files: ['**/*.html'],
    extends: [
      angular.configs.templateRecommended,
      angular.configs.templateAccessibility,
    ],
    rules: {
      // Templates (.cursor/rules/Angular-Rules.mdc): control flow, class/style bindings
      '@angular-eslint/template/prefer-control-flow': 'error',
      '@angular-eslint/template/prefer-class-binding': 'error',
      '@angular-eslint/template/no-inline-styles': [
        'error',
        {
          allowNgStyle: false,
          allowBindToStyle: true,
        },
      ],
    },
  },

  // Test files
  {
    files: ['**/*.spec.ts'],
    rules: {
      '@typescript-eslint/no-explicit-any': 'off',
      '@typescript-eslint/no-unsafe-assignment': 'off',
      '@typescript-eslint/no-unsafe-member-access': 'off',
      '@typescript-eslint/no-unsafe-call': 'off',
      '@typescript-eslint/no-unsafe-argument': 'off',
      '@typescript-eslint/no-unsafe-return': 'off',
    },
  }
);
