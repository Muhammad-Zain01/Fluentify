import { CheckCircleFilled, ClockCircleOutlined, FlagOutlined, PlusOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Checkbox, Flex, Grid, Modal, Select, Steps, Tag, Typography, theme } from 'antd'
import { useEffect, useRef, useState } from 'react'
import { generateLesson } from '../../features/lessons/api'
import { familyInfo, LESSON_INTENSITY, LESSON_LENGTHS, LESSON_SITUATIONS } from '../../features/lessons/presentation'
import { timesLabel } from '../../features/memory/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import CanvasSegmented from '../CanvasSegmented'
import MistakeExample from '../MistakeExample'
import { LessonIcon, LessonTags } from './LessonCard'

const MAX_NEEDS = 3

function NeedOption({ need, checked, disabled, onChange }) {
  const { token } = theme.useToken()
  const family = familyInfo(need.family)
  const example = need.examples[0]
  return <Card size="small" hoverable={!disabled} onClick={() => !disabled && onChange(!checked)}
    style={{ borderColor: checked ? token.colorPrimary : undefined, background: checked ? token.colorPrimaryBg : undefined, opacity: disabled ? 0.6 : 1 }}
    styles={{ body: { padding: token.paddingSM } }}>
    <Flex gap="small" align="flex-start">
      <Checkbox checked={checked} disabled={disabled} onClick={event => event.stopPropagation()} onChange={event => onChange(event.target.checked)} aria-label={need.label} />
      <Flex vertical gap={token.marginXS} style={{ flex: 1, minWidth: 0 }}>
        <Flex justify="space-between" align="center" gap="small" wrap>
          <Flex align="center" gap={token.marginXS} wrap>
            <Typography.Text strong>{need.label}</Typography.Text>
            <Tag style={semanticTone(token, family.tone)}>{family.short}</Tag>
          </Flex>
          {need.count > 0 && <Caption style={{ fontVariantNumeric: 'tabular-nums' }}>{timesLabel(need.count)}</Caption>}
        </Flex>
        {example && <MistakeExample said={example.said} better={example.better} />}
      </Flex>
    </Flex>
  </Card>
}

function LessonPreview({ lesson }) {
  const { token } = theme.useToken()
  return <Card styles={{ body: { padding: token.padding } }}>
    <Flex vertical gap={token.marginSM}>
      <Flex align="center" gap="small">
        <LessonIcon lesson={lesson} size={token.controlHeightLG} />
        <Flex vertical gap={token.marginXXS} style={{ minWidth: 0 }}>
          <Typography.Title level={5} className="page-title">{lesson.title}</Typography.Title>
          <LessonTags lesson={lesson} />
        </Flex>
      </Flex>
      <Typography.Text type="secondary">{lesson.goal}</Typography.Text>
      <Flex gap="middle" wrap>
        <Caption><ClockCircleOutlined /> About {lesson.minutes} min</Caption>
        <Caption><FlagOutlined /> {lesson.criteria.length} goals</Caption>
      </Flex>
      <Flex vertical gap={token.marginXS} role="list" aria-label="Completion criteria">
        {lesson.criteria.map((criterion, index) => <Flex key={criterion.id} gap={token.marginXS} align="baseline" role="listitem">
          <Tag>{index + 1}</Tag>
          <Typography.Text>{criterion.label}</Typography.Text>
        </Flex>)}
      </Flex>
      {lesson.trigger_levels?.length > 0 && <Flex vertical gap={token.marginXXS}>
        <Typography.Text strong>Practice gets harder step by step</Typography.Text>
        <Flex gap={token.marginXXS} wrap>{lesson.trigger_levels.map((label, index) => <Tag key={label}>{index + 1}. {label}</Tag>)}</Flex>
      </Flex>}
      {lesson.examples.length > 0 && <Caption>Uses {lesson.examples.length} {lesson.examples.length === 1 ? 'example' : 'examples'} from your own conversations.</Caption>}
    </Flex>
  </Card>
}

/** Pick needs (from remembered mistakes), shape the lesson, then Mira writes it and it is saved. */
export default function LessonGenerator({ open, needs, library, mistakesError, onClose, onCreated, onStart, starting }) {
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const personal = needs.some(need => need.personal)
  const [step, setStep] = useState(0)
  const [selected, setSelected] = useState(() => needs.slice(0, 2).map(need => need.lesson_id))
  const [extra, setExtra] = useState([])
  const [shape, setShape] = useState({ minutes: 15, situation: 'everyday', intensity: 'standard' })
  const [lesson, setLesson] = useState(null)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const requestRef = useRef(null)

  useEffect(() => () => requestRef.current?.abort(), [])

  const options = [...needs, ...extra]
  const chosen = selected.filter(id => options.some(need => need.lesson_id === id))
  const addable = library.filter(item => !item.custom && !options.some(need => need.lesson_id === item.id))

  function toggle(id, checked) {
    setSelected(current => checked ? [...current, id].slice(-MAX_NEEDS) : current.filter(item => item !== id))
  }

  function addTopic(id) {
    const item = library.find(entry => entry.id === id)
    setExtra(current => [...current, { lesson_id: id, label: item.title, family: item.family, count: 0, examples: [], personal: false }])
    toggle(id, true)
  }

  async function generate() {
    const controller = new AbortController()
    requestRef.current = controller
    setGenerating(true)
    setError('')
    try {
      const created = await generateLesson({ lessonIds: chosen, ...shape }, { signal: controller.signal })
      setLesson(created)
      setStep(2)
      onCreated(created)
    } catch (requestError) {
      if (!controller.signal.aborted) setError(requestError.message || 'The lesson could not be written. Please try again.')
    } finally {
      if (requestRef.current === controller) setGenerating(false)
    }
  }

  function close() {
    requestRef.current?.abort()
    onClose()
  }

  const footer = [
    step === 1 && <Button key="back" disabled={generating} onClick={() => setStep(0)}>Back</Button>,
    step === 0 && <Button key="next" type="primary" disabled={!chosen.length} onClick={() => setStep(1)}>Next</Button>,
    step === 1 && <Button key="generate" type="primary" loading={generating} onClick={() => { void generate() }}>{generating ? 'Writing your lesson…' : 'Generate lesson'}</Button>,
    step === 2 && <Button key="later" onClick={close}>Keep for later</Button>,
    step === 2 && <Button key="start" type="primary" loading={starting} onClick={() => onStart(lesson)}>Start lesson</Button>,
  ].filter(Boolean)

  return <Modal open={open} onCancel={close} title="Generate a lesson for your needs" footer={footer} width={mobile ? '100%' : 620} destroyOnHidden
    maskClosable={!generating}>
    <Flex vertical gap={token.margin} style={{ paddingBlock: token.paddingXS }}>
      <Steps size="small" current={step} responsive={false} items={[{ title: 'Your needs' }, { title: 'Shape it' }, { title: 'Your lesson' }]} />

      {step === 0 && <Flex vertical gap={token.marginSM}>
        {mistakesError && <Alert type="warning" showIcon title="Your mistakes could not be loaded" description="Choose from common needs instead, or try again later." />}
        <Typography.Text type="secondary">
          {personal ? `Mira noticed these in your conversations. Pick up to ${MAX_NEEDS} to work on.` : `No mistakes remembered yet. Pick up to ${MAX_NEEDS} things you want to improve.`}
        </Typography.Text>
        <Flex vertical gap={token.marginXS} role="group" aria-label="Needs to practise">
          {options.map(need => <NeedOption key={need.lesson_id} need={need} checked={selected.includes(need.lesson_id)}
            disabled={!selected.includes(need.lesson_id) && chosen.length >= MAX_NEEDS} onChange={checked => toggle(need.lesson_id, checked)} />)}
        </Flex>
        {addable.length > 0 && <Select value={null} placeholder={<><PlusOutlined /> Add another topic</>} aria-label="Add another topic" onChange={addTopic} showSearch optionFilterProp="label"
          options={addable.map(item => ({ value: item.id, label: `${item.title} · ${familyInfo(item.family).short}` }))} style={{ width: '100%' }} />}
        <Caption>{chosen.length} of {MAX_NEEDS} selected</Caption>
      </Flex>}

      {step === 1 && <Flex vertical gap={token.margin}>
        <Flex vertical gap={token.marginXS}>
          <Typography.Text strong>How long?</Typography.Text>
          <CanvasSegmented block value={shape.minutes} onChange={minutes => setShape({ ...shape, minutes })}
            options={LESSON_LENGTHS.map(minutes => ({ value: minutes, label: `${minutes} min` }))} aria-label="Lesson length" />
        </Flex>
        <Flex vertical gap={token.marginXS}>
          <Typography.Text strong>Practise it in</Typography.Text>
          <Select value={shape.situation} onChange={situation => setShape({ ...shape, situation })} aria-label="Practice situation" options={LESSON_SITUATIONS} />
        </Flex>
        <Flex vertical gap={token.marginXS}>
          <Typography.Text strong>How hard?</Typography.Text>
          <CanvasSegmented block value={shape.intensity} onChange={intensity => setShape({ ...shape, intensity })} options={LESSON_INTENSITY} aria-label="Lesson intensity" />
          <Caption>Harder lessons need more correct answers without help to finish.</Caption>
        </Flex>
        {generating && <Alert type="info" showIcon title="Mira is writing your lesson" description="She uses your own past mistakes and the situation you chose. This takes a few seconds." />}
        {error && <Alert type="error" showIcon title={error} />}
      </Flex>}

      {step === 2 && lesson && <Flex vertical gap={token.marginSM}>
        <LessonPreview lesson={lesson} />
        <Caption><CheckCircleFilled style={{ color: token.colorSuccess }} /> Saved to your lessons. Start now or come back to it later.</Caption>
      </Flex>}
    </Flex>
  </Modal>
}
