'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { add, failing } = require('../app');

test('adds two numbers', () => {
  assert.equal(add(2, 3), 5);
});

test('failure switch is off', () => {
  assert.equal(failing(), false, 'RECIPE_FIXTURE_FAIL=1 requested a controlled failure');
});
