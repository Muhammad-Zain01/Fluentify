import { Alert, Button, Flex, Form, Input, Modal, Segmented, theme } from 'antd'
import { useEffect, useState } from 'react'
import { updatePersonalMemory } from '../../features/memory/api'
import { memoryChanges, STATUS_LABELS } from '../../features/memory/presentation'
import Caption from '../Caption'

// Goals can be finished; events can be over. Facts and preferences stay active.
const STATUS_CHOICES = {
  goal: ['active', 'completed'],
  event: ['active', 'past'],
}

export default function MemoryEditModal({ item, onClose, onSaved }) {
  const { token } = theme.useToken()
  const [form] = Form.useForm()
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const statuses = item ? STATUS_CHOICES[item.kind] : null

  useEffect(() => {
    if (!item) return
    form.setFieldsValue({ label: item.label, value: item.value, status: item.status, event_date: item.event_date || '' })
  }, [item, form])

  async function save() {
    const values = await form.validateFields()
    const changes = memoryChanges(item, values)
    if (!Object.keys(changes).length) { onClose(); return }
    setSaving(true)
    setError(null)
    try {
      onSaved(await updatePersonalMemory(item.id, changes))
    } catch (failure) {
      setError(failure.message || 'The memory could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  return <Modal
    title="Edit memory" open={Boolean(item)} onCancel={onClose} destroyOnHidden width={480}
    afterOpenChange={visible => { if (!visible) setError(null) }}
    footer={<Flex justify="flex-end" gap="small">
      <Button onClick={onClose}>Cancel</Button>
      <Button type="primary" loading={saving} onClick={() => { void save() }}>Save</Button>
    </Flex>}
  >
    <Form form={form} layout="vertical" requiredMark={false} onFinish={() => { void save() }}>
      <Form.Item name="label" label="Name" style={{ marginBottom: token.marginSM }}
        rules={[{ required: true, whitespace: true, message: 'Give this memory a short name.' }, { max: 80, message: 'Keep it under 80 characters.' }]}>
        <Input maxLength={80} />
      </Form.Item>
      <Form.Item name="value" label="What Mira remembers" style={{ marginBottom: token.marginSM }}
        rules={[{ required: true, whitespace: true, message: 'Write what Mira should remember.' }, { max: 300, message: 'Keep it under 300 characters.' }]}>
        <Input.TextArea autoSize={{ minRows: 2, maxRows: 5 }} maxLength={300} showCount />
      </Form.Item>
      {item?.kind === 'event' && <Form.Item name="event_date" label="Date" style={{ marginBottom: token.marginSM }}>
        <Input type="date" aria-label="Event date" />
      </Form.Item>}
      {statuses && <Form.Item name="status" label="Status" style={{ marginBottom: token.marginSM }}>
        <Segmented options={statuses.map(value => ({ value, label: STATUS_LABELS[value] }))} />
      </Form.Item>}
      <Caption>Mira keeps your edit even if you mention this differently later.</Caption>
      {error && <Alert type="error" showIcon title={error} style={{ marginTop: token.marginSM }} />}
    </Form>
  </Modal>
}
