import { normalize } from '../src/score.js';

test('negative', () => expect(normalize(-3)).toBe(0));
test('positive', () => expect(normalize(4)).toBe(4));
