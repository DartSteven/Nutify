/** Text editor for the generated NUT files. */

import { StreamLanguage } from '@codemirror/language'
import { shell } from '@codemirror/legacy-modes/mode/shell'
import { oneDark } from '@codemirror/theme-one-dark'
import { basicSetup, EditorView } from 'codemirror'

export type ConfigEditor = {
  isActive: boolean
  getValue: () => string
  setValue: (text: string) => void
}

/** Replaces the textarea and calls onEdit for the changes made by the user. */
export function createConfigEditor(textarea: HTMLTextAreaElement, onEdit: () => void): ConfigEditor {
  let loading = false
  const view = new EditorView({
    doc: textarea.value,
    extensions: [
      basicSetup,
      StreamLanguage.define(shell),
      oneDark,
      EditorView.lineWrapping,
      EditorView.updateListener.of((update) => {
        if (update.docChanged && !loading) {
          onEdit()
        }
      }),
    ],
  })
  textarea.hidden = true
  textarea.after(view.dom)
  return {
    isActive: false,
    getValue: () => view.state.doc.toString(),
    setValue: (text) => {
      loading = true
      view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text } })
      loading = false
    },
  }
}
