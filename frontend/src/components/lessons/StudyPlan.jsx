import { CalendarOutlined, CaretRightOutlined, CheckCircleFilled, HistoryOutlined, ReloadOutlined } from '@ant-design/icons'
import { App as AntApp, Avatar, Button, Card, Drawer, Empty, Flex, Grid, Progress, Tag, Typography, theme } from 'antd'
import { useState } from 'react'
import { familyInfo, formatShortDate, PLAN_SIZES, planToday, slotLabel } from '../../features/lessons/presentation'
import { semanticTone } from '../../theme/designSystem'
import Caption from '../Caption'
import CanvasSegmented from '../CanvasSegmented'
import { LessonIcon } from './LessonCard'

const REVIEW_MINUTES = 4

function BuildPlan({ needs, building, onBuild }) {
  const { token } = theme.useToken()
  const [perDay, setPerDay] = useState(5)
  const personal = needs.some(need => need.personal)
  return <Card styles={{ body: { padding: token.paddingLG } }}>
    <Flex justify="space-between" align="center" gap="middle" wrap>
      <Flex gap="middle" align="flex-start" style={{ flex: '1 1 340px', minWidth: 0 }}>
        <Avatar shape="square" size={token.controlHeightLG} icon={<CalendarOutlined />} style={{ ...semanticTone(token, 'primary'), flexShrink: 0 }} aria-hidden="true" />
        <Flex vertical gap={token.marginXS} style={{ minWidth: 0 }}>
          <Typography.Title level={4} className="page-title" style={{ fontSize: token.fontSizeHeading4 }}>Your 30-day plan</Typography.Title>
          <Typography.Text type="secondary">
            {personal ? 'Mira turns the mistakes she remembers into a month of practice' : 'Mira builds a month of practice'}: a mix of lessons every day,
            with short reviews 1, 3, 7 and 14 days after each lesson so what you learn sticks.
          </Typography.Text>
          <Flex align="center" gap="small" wrap>
            <Caption>Lessons a day</Caption>
            <CanvasSegmented size="small" value={perDay} onChange={setPerDay} options={PLAN_SIZES.map(size => ({ value: size, label: String(size) }))} aria-label="Lessons a day" />
          </Flex>
        </Flex>
      </Flex>
      <Button type="primary" size="large" icon={<CalendarOutlined />} loading={building} onClick={() => onBuild(perDay)}>Build my 30-day plan</Button>
    </Flex>
  </Card>
}

export function SlotRow({ slot, lesson, next, starting, readOnly, onStart, onSkip }) {
  const { token } = theme.useToken()
  const compact = Grid.useBreakpoint().sm === false
  const done = slot.status === 'done'
  const review = slot.kind === 'review'
  const open = !review && lesson.status.open?.percent > 0
  const meta = [
    review ? `Quick review · about ${REVIEW_MINUTES} min` : `${familyInfo(lesson.family).label} · ${lesson.minutes} min`,
    open && !done && `${lesson.status.open.percent}% done`,
  ].filter(Boolean).join(' · ')
  const actions = <Flex align="center" gap={token.marginXS} style={{ flexShrink: 0 }}>
    {done && <Flex align="center" gap={token.marginXXS}><CheckCircleFilled style={{ color: token.colorSuccess }} /><Caption>Done</Caption></Flex>}
    {!done && !readOnly && <>
      <Button type={next ? 'primary' : 'default'} size={compact ? 'small' : 'middle'} loading={starting} icon={<CaretRightOutlined />} onClick={() => onStart(lesson, slot)}>
        {open ? 'Continue' : review ? 'Review' : 'Start'}
      </Button>
      {!review && slot.item_id && <Button type="text" size={compact ? 'small' : 'middle'} onClick={() => onSkip(slot)}>Skip</Button>}
    </>}
  </Flex>
  return <Flex align={compact ? 'flex-start' : 'center'} gap="middle" className="plan-row" role="listitem" style={{ opacity: done ? 0.65 : 1 }}>
    <LessonIcon lesson={lesson} size={token.controlHeightLG} />
    <Flex vertical gap={2} style={{ flex: 1, minWidth: 0 }}>
      <Flex align="center" gap={token.marginXS} wrap>
        <Typography.Text strong delete={done}>{lesson.title}</Typography.Text>
        {review && <Tag color="purple" variant="filled" icon={<HistoryOutlined />} style={{ marginInlineEnd: 0 }}>{slotLabel(slot)}</Tag>}
      </Flex>
      <Caption>{meta}</Caption>
      {compact && (done || !readOnly) && <div style={{ marginTop: token.marginXS }}>{actions}</div>}
    </Flex>
    {!compact && actions}
  </Flex>
}

function dayLook(day, plan, selected) {
  if (day.day === selected) return { color: 'primary', variant: 'solid' }
  const done = day.slots.filter(slot => slot.status === 'done').length
  if (done && done === day.slots.length) return { color: 'green', variant: 'filled' }
  if (day.day === plan.today) return { color: 'primary', variant: 'outlined' }
  if (done) return { color: 'primary', variant: 'filled' }
  return { color: 'default', variant: day.day < plan.today ? 'text' : 'filled' }
}

function DayStrip({ plan, selected, onSelect }) {
  return <div className="plan-days" role="list" aria-label="Plan days">
    {plan.schedule.map(day => <Button key={day.day} role="listitem" className="plan-day" {...dayLook(day, plan, selected)} onClick={() => onSelect(day.day)}
      aria-current={day.day === plan.today ? 'date' : undefined} aria-pressed={day.day === selected}
      aria-label={`Day ${day.day}, ${formatShortDate(day.date)}: ${day.done} of ${day.slots.length} done`}>{day.day}</Button>)}
  </div>
}

function PlanDrawer({ plan, open, lessonsById, onClose }) {
  const { token } = theme.useToken()
  const mobile = Grid.useBreakpoint().sm === false
  const [selected, setSelected] = useState(() => Math.min(Math.max(plan.today, 1), plan.days))
  const day = plan.schedule.find(item => item.day === selected)
  const slots = (day?.slots ?? []).filter(slot => lessonsById.has(slot.lesson_id))
  const note = selected < plan.today ? 'What you did on this day.' : selected === plan.today ? 'Today’s lessons.' : 'Planned so far. Reviews are added as you finish lessons.'
  return <Drawer open={open} onClose={onClose} size={mobile ? '100%' : 460} title="Your 30 days">
    <Flex vertical gap={token.marginLG}>
      <Flex vertical gap={token.marginXS}>
        <Caption>{plan.new_done} of {plan.new_total} lessons · {plan.reviews_done} reviews · {plan.per_day} a day</Caption>
        <DayStrip plan={plan} selected={selected} onSelect={setSelected} />
      </Flex>
      <Flex vertical gap={token.marginSM}>
        <Flex vertical gap={2}>
          <Typography.Text strong>Day {selected} · {formatShortDate(day?.date)}</Typography.Text>
          <Caption>{note}</Caption>
        </Flex>
        {slots.length ? <div className="plan-rows" role="list" aria-label={`Day ${selected} lessons`}>
          {slots.map((slot, index) => <SlotRow key={`${slot.item_id || slot.lesson_id}-${index}`} slot={slot} lesson={lessonsById.get(slot.lesson_id)} readOnly />)}
        </div> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Nothing planned for this day." />}
      </Flex>
      {plan.needs?.length > 0 && <Flex vertical gap={token.marginXS}>
        <Typography.Text strong>Built around your mistakes</Typography.Text>
        <Flex gap={token.marginXXS} wrap>{plan.needs.map(need => <Tag key={need.lesson_id} style={{ marginInlineEnd: 0 }}>{need.label}</Tag>)}</Flex>
      </Flex>}
    </Flex>
  </Drawer>
}

export default function StudyPlan({ plan, planError, needs, lessonsById, building, starting, onBuild, onStart, onSkip }) {
  const { token } = theme.useToken()
  const { modal } = AntApp.useApp()
  const [showDays, setShowDays] = useState(false)

  if (!plan) return <Flex vertical gap={token.marginXS}>
    <BuildPlan needs={needs} building={building} onBuild={onBuild} />
    {planError && <Caption type="danger">{planError}</Caption>}
  </Flex>

  const shown = planToday(plan)
  const isToday = shown?.day === plan.today
  const slots = (shown?.slots ?? []).filter(slot => lessonsById.has(slot.lesson_id))
  const shownDone = slots.filter(slot => slot.status === 'done').length
  const nextIndex = isToday ? slots.findIndex(slot => slot.status !== 'done') : -1
  const finished = plan.today > plan.days
  const monthPercent = plan.new_total ? Math.round((plan.new_done / plan.new_total) * 100) : 0

  function rebuild() {
    modal.confirm({
      title: 'Build a new 30-day plan?',
      content: 'Your new plan starts today from your latest mistakes. Lessons you already finished and their reviews are kept.',
      okText: 'Build new plan',
      onOk: () => onBuild(plan.per_day),
    })
  }

  const title = finished ? 'Your 30-day plan is done' : isToday ? 'Today' : 'Your plan starts soon'
  const eyebrow = finished ? `${plan.days} days` : `Day ${shown.day} of ${plan.days} · ${formatShortDate(shown.date)}`
  const carried = slots.filter(slot => slot.overdue && slot.status !== 'done').length
  const description = finished ? 'Every planned day is behind you. Build a new plan to keep going.'
    : !isToday ? 'Here is what the first day looks like.'
      : shownDone === slots.length && slots.length ? 'All done for today. See you tomorrow!'
        : carried ? `${carried} carried over from earlier days. Reviews come first, so what you learned keeps sticking.` : 'Reviews come first, so what you learned keeps sticking.'

  return <Card styles={{ body: { padding: token.paddingLG } }}>
    <Flex vertical gap={token.marginLG}>
      <Flex justify="space-between" align="center" gap="middle">
        <Flex vertical gap={2} style={{ minWidth: 0 }}>
          <Caption strong type="secondary" style={{ textTransform: 'uppercase', letterSpacing: 0.4 }}>{eyebrow}</Caption>
          <Typography.Title level={3} className="page-title" style={{ fontSize: token.fontSizeHeading3 }}>{title}</Typography.Title>
          <Typography.Text type="secondary">{description}</Typography.Text>
        </Flex>
        {!finished && slots.length > 0 && <Progress type="circle" size={token.controlHeightLG * 1.5} percent={Math.round((shownDone / slots.length) * 100)}
          strokeColor={shownDone === slots.length ? token.colorSuccess : token.colorPrimary} railColor={token.colorFillSecondary}
          format={() => <span style={{ fontSize: token.fontSize, fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>{shownDone}/{slots.length}</span>}
          aria-label={`${shownDone} of ${slots.length} lessons done today`} />}
      </Flex>

      {!finished && (slots.length ? <div className="plan-rows" role="list" aria-label="Today's lessons">
        {slots.map((slot, index) => {
          const key = slot.item_id || `review-${slot.lesson_id}`
          return <SlotRow key={`${key}-${index}`} slot={slot} lesson={lessonsById.get(slot.lesson_id)} next={index === nextIndex} starting={starting === key}
            readOnly={!isToday} onStart={onStart} onSkip={onSkip} />
        })}
      </div> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Nothing planned for today." />)}

      <Flex vertical gap={token.marginXS}>
        <Flex justify="space-between" align="center" gap="small" wrap>
          <Caption>{plan.new_done} of {plan.new_total} lessons done this month</Caption>
          <Flex gap={token.marginXXS}>
            <Button size="small" type="text" icon={<CalendarOutlined />} onClick={() => setShowDays(true)}>See all 30 days</Button>
            <Button size="small" type="text" icon={<ReloadOutlined />} loading={building} onClick={rebuild}>Rebuild</Button>
          </Flex>
        </Flex>
        <Progress percent={monthPercent} showInfo={false} size={{ height: 6 }} strokeColor={token.colorPrimary} railColor={token.colorFillSecondary}
          aria-label={`${plan.new_done} of ${plan.new_total} lessons done this month`} style={{ margin: 0 }} />
      </Flex>
    </Flex>
    {showDays && <PlanDrawer open plan={plan} lessonsById={lessonsById} onClose={() => setShowDays(false)} />}
  </Card>
}
