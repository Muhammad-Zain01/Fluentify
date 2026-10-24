import { Collapse, Flex, Tag, Typography } from 'antd'

/** The same definitions used by lesson teaching and assessment, resolved from vocabulary seeds. */
export default function LessonVocabulary({ vocabulary = [], introduced = [], defaultOpen = false }) {
  if (!vocabulary.length) return null
  return <Collapse size="small" defaultActiveKey={defaultOpen ? ['vocabulary'] : []} items={[{
    key: 'vocabulary', label: `Target vocabulary (${vocabulary.length})`,
    children: <Flex vertical gap="middle" role="list" aria-label="Target vocabulary definitions">
      {vocabulary.map(item => <Flex vertical gap="small" role="listitem" key={`${item.item_type}:${item.term}`}>
        <Flex align="center" gap="small" wrap>
          <Typography.Text strong>{item.term}</Typography.Text>
          {item.cefr_level && <Tag>{item.cefr_level}</Tag>}
          {introduced.includes(item.term) && <Tag color="success">Introduced</Tag>}
        </Flex>
        <Typography.Text>{item.definition}</Typography.Text>
        {item.example_sentence && <Typography.Text type="secondary">{item.example_sentence}</Typography.Text>}
      </Flex>)}
    </Flex>,
  }]} />
}
