export interface Rates { freeMinutes: number; car: number; motorcycle: number; other: number }
export const defaultRates: Rates = { freeMinutes: 10, car: 30, motorcycle: 10, other: 50 }

/** Each started hour is charged once the stay is longer than the free period. */
export function estimateFee(minutes: number, vehicleType: string, rates: Rates): number {
  if (minutes <= rates.freeMinutes) return 0
  const rate = vehicleType === 'car' ? rates.car : vehicleType === 'motorcycle' ? rates.motorcycle : rates.other
  return Math.ceil(minutes / 60) * rate
}

export const minutesBetween = (from: string, to: number) => Math.max(0, (to - Date.parse(from)) / 60000)

export function duration(minutes: number) {
  const total = Math.floor(minutes)
  return total < 60 ? `${total} min` : `${Math.floor(total / 60)} h ${total % 60} min`
}

export function csv(rows: (string | number)[][]) {
  // A leading = + - @ would be run as a formula by spreadsheet programs.
  return rows.map(row => row.map(cell => {
    const text = String(cell)
    return '"' + (/^[=+\-@]/.test(text) ? "'" + text : text).replace(/"/g, '""') + '"'
  }).join(',')).join('\r\n')
}
