/** Development variant of the translating JSX runtime. */

import * as runtime from 'react/jsx-dev-runtime'

import { translateProps } from './translateProps'

export const Fragment = runtime.Fragment

export const jsxDEV: typeof runtime.jsxDEV = (type, props, key, isStatic, source, self) =>
  runtime.jsxDEV(type, translateProps(type, props as Record<string, unknown>), key, isStatic, source, self)
