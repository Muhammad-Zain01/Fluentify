import { ThunderboltOutlined } from '@ant-design/icons'
import { Alert, Button, Flex, Form, Input, Modal, Select, Space, Switch, Typography, theme } from 'antd'
import { useEffect, useRef, useState } from 'react'
import { createVocabulary, defineVocabulary, updateVocabulary } from '../../features/vocabulary/api'
import { ITEM_TYPES, PARTS_OF_SPEECH } from '../../features/vocabulary/presentation'

const emptyItem = { term: '', item_type: 'word', part_of_speech: null, definition: '', example_sentence: '', is_active: true }

export default function VocabularyFormModal({ item, open, onClose, onSaved }) {
  const { token } = theme.useToken()
  const [form] = Form.useForm()
  const itemType = Form.useWatch('item_type', form)
  const [defining, setDefining] = useState(false)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState(null)
  const defineRef = useRef(null)
  const editing = Boolean(item)

  useEffect(() => {
    if (!open) return
    form.setFieldsValue(item ? { ...emptyItem, ...item, example_sentence: item.example_sentence || '' } : emptyItem)
    setNotice(null)
  }, [open, item, form])

  useEffect(() => () => defineRef.current?.abort(), [])

  async function define() {
    const term = form.getFieldValue('term')?.trim()
    if (!term) { form.validateFields(['term']); return }
    defineRef.current?.abort()
    const controller = new AbortController()
    defineRef.current = controller
    setDefining(true)
    setNotice(null)
    try {
      const draft = await defineVocabulary(term, { signal: controller.signal })
      if (!draft.recognized) {
        setNotice({ type: 'warning', text: 'This doesn’t look like a common English word or phrase. Check the spelling, or write your own definition.' })
        return
      }
      form.setFieldsValue({
        term: draft.term, item_type: draft.item_type, part_of_speech: draft.part_of_speech,
        definition: draft.definition, example_sentence: draft.example_sentence || '',
      })
      form.setFields([{ name: 'term', errors: [] }])
    } catch (error) {
      if (!controller.signal.aborted) setNotice({ type: 'info', text: error.message || 'A definition could not be generated. You can type one instead.' })
    } finally {
      if (defineRef.current === controller) { defineRef.current = null; setDefining(false) }
    }
  }

  async function save() {
    let values
    try { values = await form.validateFields() } catch { return }
    const fields = { ...values, part_of_speech: values.item_type === 'word' ? values.part_of_speech || null : null }
    setSaving(true)
    setNotice(null)
    try {
      const saved = editing ? await updateVocabulary(item.id, fields) : await createVocabulary(fields)
      onSaved(saved, editing)
    } catch (error) {
      if (error.status === 409) form.setFields([{ name: 'term', errors: [error.message] }])
      else setNotice({ type: 'error', text: error.message || 'The item could not be saved.' })
    } finally {
      setSaving(false)
    }
  }

  return <Modal
    title={editing ? 'Edit vocabulary' : 'Add vocabulary'} open={open} onCancel={onClose} destroyOnHidden
    footer={<Flex justify="flex-end" gap="small">
      <Button onClick={onClose}>Cancel</Button>
      <Button type="primary" loading={saving} disabled={defining} onClick={save}>{editing ? 'Save' : 'Add'}</Button>
    </Flex>}
  >
    <Form form={form} layout="vertical" requiredMark={false} initialValues={emptyItem} onFinish={save}>
      <Form.Item label="Word or phrase" required style={{ marginBottom: token.marginSM }}>
        <Space.Compact block>
          <Form.Item name="term" noStyle rules={[{ required: true, whitespace: true, message: 'Enter a word or phrase.' }, { max: 120, message: 'Keep it under 120 characters.' }]}>
            <Input autoFocus={!editing} placeholder="e.g. look forward to" maxLength={120}
              onPressEnter={event => { event.preventDefault(); if (!editing) void define() }} />
          </Form.Item>
          <Button icon={<ThunderboltOutlined />} loading={defining} onClick={() => { void define() }}>{editing ? 'Regenerate' : 'Get definition'}</Button>
        </Space.Compact>
      </Form.Item>
      {notice && <Alert type={notice.type} showIcon title={notice.text} style={{ marginBottom: token.marginSM }} />}
      <Flex gap="small">
        <Form.Item name="item_type" label="Type" style={{ flex: 1, marginBottom: token.marginSM }}>
          <Select options={ITEM_TYPES} aria-label="Type" />
        </Form.Item>
        {itemType === 'word' && <Form.Item name="part_of_speech" label="Part of speech" style={{ flex: 1, marginBottom: token.marginSM }}>
          <Select allowClear placeholder="Optional" aria-label="Part of speech" options={PARTS_OF_SPEECH.map(value => ({ value, label: value }))} />
        </Form.Item>}
      </Flex>
      <Form.Item name="definition" label="Definition" style={{ marginBottom: token.marginSM }}
        rules={[{ required: true, whitespace: true, message: 'Add a definition, or use Get definition.' }, { max: 300, message: 'Keep it under 300 characters.' }]}>
        <Input.TextArea autoSize={{ minRows: 2, maxRows: 4 }} maxLength={300} placeholder="A short, simple meaning" />
      </Form.Item>
      <Form.Item name="example_sentence" label="Example" style={{ marginBottom: token.marginSM }} rules={[{ max: 300, message: 'Keep it under 300 characters.' }]}>
        <Input.TextArea autoSize={{ minRows: 1, maxRows: 3 }} maxLength={300} placeholder="Optional" />
      </Form.Item>
      <Flex align="center" gap="small">
        <Form.Item name="is_active" valuePropName="checked" noStyle><Switch size="small" aria-label="Practice in sessions" /></Form.Item>
        <Typography.Text style={{ fontSize: token.fontSizeSM }}>Practice in sessions</Typography.Text>
      </Flex>
    </Form>
  </Modal>
}
