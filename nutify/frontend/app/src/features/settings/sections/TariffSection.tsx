/**
 * Electricity prices by period.
 *
 * Rules are checked from top to bottom; the first match sets the price.
 */

import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { getTariff, saveTariff, type TariffDocument, type TariffRule } from '../../../lib/api/energy'
import { Choices } from '../../../components/Choices'

const NEW_RULE: TariffRule = { name: '', price: 0, months: [], weekdays: [], start: '00:00', end: '00:00', day_type: '' }

// 5 January 2026 is a Monday, which matches weekday 0 in the API.
const WEEKDAYS = Array.from({ length: 7 }, (_, index) => index)
const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1)

function weekdayName(weekday: number): string {
  return new Intl.DateTimeFormat(document.documentElement.lang, { weekday: 'short', timeZone: 'UTC' }).format(Date.UTC(2026, 0, 5 + weekday))
}

function monthName(month: number): string {
  return new Intl.DateTimeFormat(document.documentElement.lang, { month: 'short', timeZone: 'UTC' }).format(Date.UTC(2026, month - 1, 1))
}

function TariffForm({ initial, targetId }: { initial: TariffDocument; targetId: number | null }) {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState(initial)
  const [prices, setPrices] = useState(() => initial.rules.map((rule) => String(rule.price)))
  const [newDay, setNewDay] = useState({ date: '', type: '' })
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ failed: boolean; text: string } | null>(null)

  const setRules = (rules: TariffRule[], nextPrices = prices) => {
    setDraft({ ...draft, rules })
    setPrices(nextPrices)
  }
  const updateRule = (index: number, change: Partial<TariffRule>) => {
    setRules(draft.rules.map((rule, position) => (position === index ? { ...rule, ...change } : rule)))
  }
  const moveUp = (index: number) => {
    const order = draft.rules.map((_, position) => position)
    order.splice(index - 1, 0, ...order.splice(index, 1))
    setRules(order.map((position) => draft.rules[position]), order.map((position) => prices[position]))
  }

  const save = async () => {
    setBusy(true)
    setMessage(null)
    try {
      const rules = draft.rules.map((rule, index) => {
        const price = Number(prices[index].replace(',', '.'))
        if (prices[index].trim() === '' || !Number.isFinite(price)) {
          throw new Error('Each period needs a price')
        }
        return { ...rule, price }
      })
      const saved = await saveTariff({ ...draft, rules }, targetId)
      setDraft(saved)
      setPrices(saved.rules.map((rule) => String(rule.price)))
      await queryClient.invalidateQueries({ queryKey: ['energy'] })
      setMessage({ failed: false, text: 'Electricity prices saved.' })
    } catch (error) {
      setMessage({ failed: true, text: error instanceof Error ? error.message : 'Operation failed' })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        void save()
      }}
    >
      <label className="tariff_enable">
        <input
          type="checkbox"
          checked={draft.enabled}
          onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })}
        />
        <span>Use different prices by period</span>
      </label>

      {draft.rules.map((rule, index) => (
        <div key={index} className="tariff_rule">
          <div className="tariff_rule_fields">
            <label>
              <span>Name</span>
              <input className="options_input" maxLength={80} value={rule.name} onChange={(event) => updateRule(index, { name: event.target.value })} />
            </label>
            <label>
              <span>Price per kWh</span>
              <input
                className="options_input"
                inputMode="decimal"
                required
                value={prices[index]}
                onChange={(event) => setPrices(prices.map((price, position) => (position === index ? event.target.value : price)))}
              />
            </label>
            <label>
              <span>From</span>
              <input className="options_input" type="time" required value={rule.start} onChange={(event) => updateRule(index, { start: event.target.value })} />
            </label>
            <label>
              <span>To</span>
              <input className="options_input" type="time" required value={rule.end} onChange={(event) => updateRule(index, { end: event.target.value })} />
            </label>
            <label>
              <span>Day type (optional)</span>
              <input className="options_input" maxLength={40} value={rule.day_type} onChange={(event) => updateRule(index, { day_type: event.target.value })} />
            </label>
          </div>
          <Choices emptyText="Always" label="Weekdays" values={rule.weekdays} all={WEEKDAYS} nameOf={weekdayName} onChange={(weekdays) => updateRule(index, { weekdays })} />
          <Choices emptyText="Always" label="Months" values={rule.months} all={MONTHS} nameOf={monthName} onChange={(months) => updateRule(index, { months })} />
          <div className="profile_editor_actions">
            <button type="button" className="options_btn options_btn_secondary" disabled={index === 0} onClick={() => moveUp(index)}>
              Move up
            </button>
            <button
              type="button"
              className="options_btn options_btn_secondary"
              onClick={() => setRules(
                draft.rules.filter((_, position) => position !== index),
                prices.filter((_, position) => position !== index),
              )}
            >
              Remove
            </button>
          </div>
        </div>
      ))}
      <button
        type="button"
        className="options_btn options_btn_secondary"
        onClick={() => setRules([...draft.rules, NEW_RULE], [...prices, ''])}
      >
        <i className="fas fa-plus" aria-hidden="true" /> Add period
      </button>

      <div className="tariff_rule">
        <h3>Special days</h3>
        <p className="card_subtitle">
          Give a date a day type, such as red or holiday, for tariffs whose price depends on the day.
        </p>
        <div className="tariff_rule_fields">
          <label>
            <span>Date</span>
            <input className="options_input" type="date" value={newDay.date} onChange={(event) => setNewDay({ ...newDay, date: event.target.value })} />
          </label>
          <label>
            <span>Day type</span>
            <input className="options_input" maxLength={40} value={newDay.type} onChange={(event) => setNewDay({ ...newDay, type: event.target.value })} />
          </label>
          <button
            type="button"
            className="options_btn options_btn_secondary"
            disabled={!newDay.date || !newDay.type.trim()}
            onClick={() => {
              setDraft({ ...draft, special_days: { ...draft.special_days, [newDay.date]: newDay.type.trim() } })
              setNewDay({ ...newDay, date: '' })
            }}
          >
            Add day
          </button>
        </div>
        <div className="tariff_days">
          {Object.entries(draft.special_days).sort().map(([day, type]) => (
            <button
              key={day}
              type="button"
              className="tariff_choice is-selected"
              title="Remove"
              onClick={() => setDraft({
                ...draft,
                special_days: Object.fromEntries(Object.entries(draft.special_days).filter(([key]) => key !== day)),
              })}
            >
              <span translate="no">{`${day}: ${type}`}</span> <i className="fas fa-xmark" aria-hidden="true" />
            </button>
          ))}
        </div>
      </div>

      {message ? <p className={message.failed ? 'text-danger' : 'text-success'}>{message.text}</p> : null}
      <button type="submit" className="options_btn" disabled={busy}>Save</button>
    </form>
  )
}

export function TariffSection({ targetId }: { targetId: number | null }) {
  const { data } = useQuery({
    queryKey: ['settings', 'tariff', targetId],
    queryFn: () => getTariff(targetId),
    refetchOnWindowFocus: false,
    staleTime: 0,
    gcTime: 0,
  })

  return (
    <div className="combined_card mt-4">
      <div className="card_header">
        <h2>Prices by Period</h2>
        <p className="card_subtitle">
          Peak, off-peak, weekend and seasonal prices. Periods are checked from top to bottom and the first match applies;
          outside them the cost per kWh above is used. Equal times cover the whole day. Past costs are recalculated too.
        </p>
      </div>
      {data ? <TariffForm key={targetId ?? 'single'} initial={data} targetId={targetId} /> : null}
    </div>
  )
}
