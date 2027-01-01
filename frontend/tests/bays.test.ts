import { describe, expect, it } from 'vitest'
import { splitRow, type Point } from '../src/services/bayGeometry'

describe('splitting a row of bays', () => {
  it('divides a flat row equally', () => {
    const row = splitRow([[0, 0], [.8, 0], [.8, .2], [0, .2]], 4)
    expect(row).toHaveLength(4)
    expect(row[1][0][0]).toBeCloseTo(.2)
    expect(row[3][2]).toEqual([expect.closeTo(.8), expect.closeTo(.2)])
  })
  it('makes distant bays smaller and keeps the clicked corners', () => {
    const corners: Point[] = [[0, .2], [1, .4], [1, .5], [0, .9]]     // the right end is further away
    const row = splitRow(corners, 2)
    expect(row[0][0]).toEqual([expect.closeTo(0), expect.closeTo(.2)])
    expect(row[1][2]).toEqual([expect.closeTo(1), expect.closeTo(.5)])
    expect(row[0][1][0]).toBeGreaterThan(.5)
  })
  it('never returns invalid numbers for badly clicked corners', () => {
    for (const c of [[[0, 0], [1, 1], [1, 0], [0, 1]], [[.1, .1], [.1, .1], [.1, .1], [.1, .1]]] as Point[][])
      expect(splitRow(c, 3).flat(2).every(Number.isFinite)).toBe(true)
  })
})
