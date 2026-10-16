import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  CATEGORIES, categoryDistribution, categoryLabel, highlightParts, typeLabel, typeTag, vocabularyFilters, vocabularyQuery,
} from '../src/features/vocabulary/presentation.js'

test('vocabulary filters accept only known values from the URL', () => {
  assert.deepEqual(vocabularyFilters(new URLSearchParams('status=active&type=idiom&category=feelings&level=C1&sort=term&order=desc&page=3&q=  cake ')),
    { status: 'active', type: 'idiom', category: 'feelings', level: 'C1', sort: 'term', order: 'desc', search: 'cake', page: 3 })
  assert.deepEqual(vocabularyFilters(new URLSearchParams('status=archived&type=slang&category=sports&level=D1&sort=definition&order=up&page=-2')),
    { status: 'all', type: null, category: null, level: null, sort: 'created_at', order: 'desc', search: '', page: 1 })
  assert.equal(vocabularyFilters(new URLSearchParams('sort=term')).order, 'asc')
  assert.equal(vocabularyFilters(new URLSearchParams('page=abc')).page, 1)
  assert.equal(vocabularyFilters(new URLSearchParams(`q=${'x'.repeat(200)}`)).search.length, 120)
})

test('vocabulary query maps page filters to API parameters', () => {
  assert.equal(vocabularyQuery(), 'status=all&page=1&page_size=10&sort_by=created_at&order=desc')
  assert.deepEqual(Object.fromEntries(new URLSearchParams(vocabularyQuery({ category: 'money', level: 'B2', sort: 'cefr_level', order: 'asc', page: 3 }))),
    { status: 'all', page: '3', page_size: '10', sort_by: 'cefr_level', order: 'asc', category: 'money', cefr_level: 'B2' })
  const params = new URLSearchParams(vocabularyQuery({ status: 'active', type: 'phrasal_verb', search: 'look & see', pageSize: 6, sort: 'updated_at' }))
  assert.deepEqual(Object.fromEntries(params),
    { status: 'active', page: '1', page_size: '6', sort_by: 'updated_at', order: 'desc', item_type: 'phrasal_verb', search: 'look & see' })
})

test('examples highlight the item, including common word endings', () => {
  const match = parts => parts.filter(part => part.match).map(part => part.text)
  assert.deepEqual(match(highlightParts('I am looking forward to seeing you.', 'look forward to')), ['looking forward to'])
  assert.deepEqual(match(highlightParts('The policy mitigates risk.', 'mitigate')), ['mitigates'])
  assert.deepEqual(match(highlightParts('Is this map Accurate?', 'accurate')), ['Accurate'])
  assert.deepEqual(highlightParts('Go today.', 'to'), [{ text: 'Go today.', match: false }])
  assert.deepEqual(highlightParts('Cost (a lot).', 'a lot (of)'), [{ text: 'Cost (a lot).', match: false }])
  assert.deepEqual(highlightParts('', 'anything'), [{ text: '', match: false }])
  assert.equal(highlightParts('It was a real bargain.', 'bargain').map(part => part.text).join(''), 'It was a real bargain.')
})

test('type tags use the part of speech for words and the type otherwise', () => {
  assert.deepEqual(typeTag({ item_type: 'word', part_of_speech: 'adjective' }), { label: 'Adjective', color: 'blue' })
  assert.deepEqual(typeTag({ item_type: 'word', part_of_speech: null }), { label: 'Word', color: 'default' })
  assert.deepEqual(typeTag({ item_type: 'phrasal_verb', part_of_speech: null }), { label: 'Phrasal verb', color: 'orange' })
  assert.deepEqual(typeTag({ item_type: 'word', part_of_speech: 'preposition' }), { label: 'Preposition', color: 'default' })
})

test('category distribution keeps the four largest and groups the rest', () => {
  const rows = [
    { category: 'phrasal_verbs', count: 50 }, { category: 'connectors', count: 20 }, { category: 'money', count: 10 },
    { category: 'travel', count: 10 }, { category: 'health', count: 6 }, { category: null, count: 4 },
  ]
  assert.deepEqual(categoryDistribution(rows), [
    { name: 'Phrasal verbs', count: 50, value: 50 }, { name: 'Connectors', count: 20, value: 20 },
    { name: 'Money', count: 10, value: 10 }, { name: 'Travel', count: 10, value: 10 }, { name: 'Others', count: 10, value: 10 },
  ])
  assert.deepEqual(categoryDistribution([{ category: 'money', count: 3 }]), [{ name: 'Money', count: 3, value: 100 }])
  assert.deepEqual(categoryDistribution([]), [])
})

test('type labels are readable and unknown types pass through', () => {
  assert.equal(typeLabel('phrasal_verb'), 'Phrasal verb')
  assert.equal(typeLabel('other'), 'other')
})

test('category labels cover every backend category and unknown ones pass through', () => {
  assert.equal(CATEGORIES.length, 18)
  assert.equal(new Set(CATEGORIES.map(category => category.value)).size, 18)
  assert.equal(categoryLabel('alternatives'), 'Better word choices')
  assert.equal(categoryLabel('other'), 'other')
})
