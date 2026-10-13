import { Button, Flex } from 'antd'

/** Single-choice filter shown as separate rounded chips; the selected chip is primary. */
export default function FilterChips({ options, value, onChange, label, size }) {
  return <Flex gap="small" role="radiogroup" aria-label={label} className="data-table-chips">
    {options.map(option => {
      const selected = option.value === value
      return <Button key={option.value} shape="round" size={size} type={selected ? 'primary' : 'default'}
        role="radio" aria-checked={selected} onClick={() => { if (!selected) onChange(option.value) }}>
        {option.label}
      </Button>
    })}
  </Flex>
}
