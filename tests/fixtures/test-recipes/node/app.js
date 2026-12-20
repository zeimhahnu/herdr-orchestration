'use strict';

function add(left, right) {
  return left + right;
}

function failing() {
  return process.env.RECIPE_FIXTURE_FAIL === '1';
}

module.exports = { add, failing };
