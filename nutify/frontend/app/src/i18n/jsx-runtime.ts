/** React's JSX runtime with translated texts. Selected in vite.config.ts. */

import * as runtime from 'react/jsx-runtime'

import { translateProps } from './translateProps'

export const Fragment = runtime.Fragment

export const jsx: typeof runtime.jsx = (type, props, key) =>
  runtime.jsx(type, translateProps(type, props as Record<string, unknown>), key)

export const jsxs: typeof runtime.jsxs = (type, props, key) =>
  runtime.jsxs(type, translateProps(type, props as Record<string, unknown>), key)
