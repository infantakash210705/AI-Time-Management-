import { describe, expect, it } from 'vitest'
import { addDays, clamp, fmtDur, fromInputLocal, pct, riskClass, startOfWeek, toInputLocal } from './util'

describe('util', () => {
  it('formats durations', () => { expect(fmtDur(45)).toBe('45 min'); expect(fmtDur(120)).toBe('2 h'); expect(fmtDur(135)).toBe('2 h 15 min') })
  it('formats percentages and clamps', () => { expect(pct(0.756)).toBe('76%'); expect(clamp(5, 0, 3)).toBe(3) })
  it('classifies risk', () => { expect(riskClass(70)).toBe('bad'); expect(riskClass(40)).toBe('mid'); expect(riskClass(5)).toBe('') })
  it('week starts on Monday', () => { expect(startOfWeek(new Date('2026-11-13T10:00:00')).getDay()).toBe(1); expect(addDays(new Date('2026-11-13'), 2).getDate()).toBe(15) })
  it('round-trips datetime-local values', () => { const v = toInputLocal('2026-11-13T10:30:00Z'); expect(fromInputLocal(v)).toBe('2026-11-13T10:30:00.000Z') })
})
