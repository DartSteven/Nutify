/** Group of toggle buttons for picking several values, such as weekdays. */

type ChoicesProps<Value extends string | number> = {
  label: string
  values: Value[]
  all: Value[]
  nameOf: (value: Value) => string
  onChange: (values: Value[]) => void
  /** Text shown while nothing is picked. */
  emptyText: string
}

export function Choices<Value extends string | number>({
  label, values, all, nameOf, onChange, emptyText,
}: ChoicesProps<Value>) {
  const toggle = (value: Value) => {
    onChange(all.filter((item) => (item === value ? !values.includes(item) : values.includes(item))))
  }

  return (
    <fieldset className="tariff_choices">
      <legend>{label}</legend>
      {all.map((value) => (
        <button
          key={value}
          type="button"
          className={`tariff_choice ${values.includes(value) ? 'is-selected' : ''}`.trim()}
          aria-pressed={values.includes(value)}
          onClick={() => toggle(value)}
        >
          {nameOf(value)}
        </button>
      ))}
      {values.length === 0 ? <span className="stat-detail">{emptyText}</span> : null}
    </fieldset>
  )
}
