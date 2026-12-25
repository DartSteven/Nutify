/** Translates the visible texts of an element while it is created. */

import { t } from './translate'

type Props = Record<string, unknown>

const TEXT_PROPS = ['title', 'placeholder', 'aria-label', 'alt']
const RAW_ELEMENTS = new Set<unknown>(['code', 'pre', 'textarea', 'style', 'script', 'kbd'])

function translateChild(child: unknown): unknown {
  return typeof child === 'string' ? t(child) : child
}

export function translateProps(type: unknown, props: Props): Props {
  if (props.translate === 'no' || RAW_ELEMENTS.has(type)) {
    return props
  }

  let result = props
  const set = (name: string, value: unknown) => {
    if (value === props[name]) {
      return
    }
    if (result === props) {
      result = { ...props }
    }
    result[name] = value
  }

  const { children } = props
  if (typeof children === 'string') {
    set('children', t(children))
    // Without a value attribute, the browser would submit the translated label.
    if (type === 'option' && result !== props && props.value === undefined) {
      set('value', children)
    }
  } else if (Array.isArray(children) && children.some((child) => typeof child === 'string')) {
    set('children', children.map(translateChild))
  }

  if (typeof type === 'string') {
    for (const name of TEXT_PROPS) {
      const value = props[name]
      if (typeof value === 'string') {
        set(name, t(value))
      }
    }
  }
  return result
}
