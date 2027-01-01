import { describe, expect, it } from 'vitest'
import { csv, defaultRates, duration, estimateFee } from '../src/services/fees'

describe('parking fee estimates', () => {
  it('is free within the grace period, then charges each started hour', () => {
    expect(estimateFee(10, 'car', defaultRates)).toBe(0)
    expect(estimateFee(11, 'car', defaultRates)).toBe(30)
    expect(estimateFee(61, 'car', defaultRates)).toBe(60)
    expect(estimateFee(30, 'motorcycle', defaultRates)).toBe(10)
    expect(estimateFee(30, 'bus', defaultRates)).toBe(50)
  })
  it('formats durations and neutralises spreadsheet formulas', () => {
    expect(duration(125.9)).toBe('2 h 5 min')
    expect(csv([['=1+1', 'a"b']])).toBe('"\'=1+1","a""b"')
  })
})
