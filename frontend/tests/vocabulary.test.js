import assert from 'node:assert/strict'
import { test } from 'node:test'
import { CATEGORIES, categoryLabel, typeLabel, vocabularyFilters, vocabularyQuery } from '../src/features/vocabulary/presentation.js'

test('vocabulary filters accept only known values from the URL', () => {
  assert.deepEqual(vocabularyFilters(new URLSearchParams('status=active&type=idiom&category=feelings&level=C1&sort=term&page=3&q=  cake ')),
    { status: 'active', type: 'idiom', category: 'feelings', level: 'C1', sort: 'term', search: 'cake', page: 3 })
  assert.deepEqual(vocabularyFilters(new URLSearchParams('status=archived&type=slang&category=sports&level=D1&sort=oldest&page=-2')),
    { status: 'all', type: null, category: null, level: null, sort: 'newest', search: '', page: 1 })
  assert.equal(vocabularyFilters(new URLSearchParams('page=abc')).page, 1)
  assert.equal(vocabularyFilters(new URLSearchParams(`q=${'x'.repeat(200)}`)).search.length, 120)
})

test('vocabulary query maps page filters to API parameters', () => {
  assert.equal(vocabularyQuery(), 'status=all&page=1&page_size=50')
  assert.deepEqual(Object.fromEntries(new URLSearchParams(vocabularyQuery({ category: 'money', level: 'B2', sort: 'term', page: 3 }))),
    { status: 'all', page: '3', page_size: '50', category: 'money', cefr_level: 'B2', sort_by: 'term', order: 'asc' })
  const params = new URLSearchParams(vocabularyQuery({ status: 'active', type: 'phrasal_verb', search: 'look & see', limit: 6 }))
  assert.deepEqual(Object.fromEntries(params), { status: 'active', page: '1', page_size: '6', item_type: 'phrasal_verb', search: 'look & see' })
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
