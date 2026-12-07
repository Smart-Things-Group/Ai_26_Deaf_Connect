const assert = require('node:assert/strict');
const test = require('node:test');
const { removeLastSign } = require('../web/sign_review.js');

test('removes one word from the final server event while preserving prior text', () => {
  const original = { id: 'a|b', text: 'Câu đã dịch trước TÔI BẠN', parts: [
    { id: 'a', text: 'Câu đã dịch trước', words: ['TÔI'] },
    { id: 'b', text: 'Câu đã dịch sau', words: ['TÔI', 'BẠN'] },
  ] };
  const result = removeLastSign(original);
  assert.equal(result.text, 'Câu đã dịch trước TÔI');
  assert.equal(result.id, 'a|b');
  assert.deepEqual(result.parts[0], original.parts[0]);
  assert.deepEqual(original.parts[1].words, ['TÔI', 'BẠN']);
  assert.deepEqual(removeLastSign(result), {
    id: 'a', text: 'Câu đã dịch trước',
    parts: [{ id: 'a', text: 'Câu đã dịch trước', words: ['TÔI'] }],
  });
});

test('removes only the final event when it has no words', () => {
  const result = removeLastSign({ id: 'a|b', parts: [
    { id: 'a', text: 'Câu đầu', words: ['TÔI'] },
    { id: 'b', text: 'Câu sau', words: [] },
  ] });
  assert.equal(result.text, 'Câu đầu');
  assert.equal(result.id, 'a');
  assert.equal(removeLastSign(result), null);
});

test('removes the final event without erasing earlier events that have no words', () => {
  const result = removeLastSign({ id: 'a|b', parts: [
    { id: 'a', text: 'Câu không có từ', words: [] },
    { id: 'b', text: 'Câu có từ', words: ['TÔI'] },
  ] });
  assert.equal(result.text, 'Câu không có từ');
  assert.equal(result.id, 'a');
});
