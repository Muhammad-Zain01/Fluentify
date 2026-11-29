import { AutoComplete } from 'antd'
import { useState } from 'react'

/** A model ID: pick from the provider's list or type one. It saves on selection, Enter or leaving the field. */
export default function ModelField({ value, models, loading, disabled, onSave, ...props }) {
  const [draft, setDraft] = useState(null)

  function commit(next) {
    const model = (next ?? '').trim()
    setDraft(null)
    if (model && model !== value) onSave(model)
  }

  // Before typing, show the whole list rather than only matches for the saved ID.
  const query = (draft ?? '').toLowerCase()
  const options = models.filter(model => model.id.toLowerCase().includes(query)).map(model => ({ value: model.id }))

  return <AutoComplete {...props} value={draft ?? value} options={options} disabled={disabled} className="settings-model-field"
    popupMatchSelectWidth={360} notFoundContent={loading ? 'Loading models…' : null}
    onChange={setDraft} onSelect={commit} onBlur={() => { if (draft !== null) commit(draft) }}
    onKeyDown={event => { if (event.key === 'Enter' && draft !== null) commit(draft) }} />
}
