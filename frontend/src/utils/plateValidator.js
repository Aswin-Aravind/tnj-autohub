const VALID_INDIAN_STATE_CODES =
  'AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|MH|ML|MN|MP|MZ|NL|OD|OR|PB|PY|RJ|SK|TG|TN|TR|TS|UA|UK|UP|WB'

const STATE_PLATE_RE = new RegExp(
  `^(?:DL(?:0[1-9]|[1-9][0-9]|[1-9])[A-Z]{1,3}(?!0000)[0-9]{4}|(?:${VALID_INDIAN_STATE_CODES})(?:0[1-9]|[1-9][0-9])[A-Z]{0,3}(?!0000)[0-9]{4})$`
)

const BH_PLATE_RE = /^(?:0[1-9]|[1-9][0-9])BH(?!0000)[0-9]{4}[A-Z]{1,2}$/

/**
 * Strip anything other than A-Z / 0-9 (no spaces, hyphens, commas, colons, etc.)
 */
export function sanitizePlateInput(raw) {
  return String(raw || '')
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, '')
    .slice(0, 11)
}

/**
 * Validate official Indian registration plate sequences:
 * - State/UT: e.g. KL07AB1234, KL07A1234, KL071234, MH12ABC1234, DL1CAB1234
 * - Bharat (BH): e.g. 23BH1234AB, 24BH0001A
 */
export function validateIndianPlate(raw) {
  const str = String(raw || '')
  if (!str) {
    return {
      valid: false,
      normalized: '',
      formatLabel: null,
      error: 'Vehicle registration number is required.',
    }
  }
  if (/[^A-Za-z0-9]/.test(str)) {
    return {
      valid: false,
      normalized: sanitizePlateInput(str),
      formatLabel: null,
      error: 'Only letters & numbers allowed (no spaces, hyphens, commas, or colons).',
    }
  }
  const normalized = str.toUpperCase()
  if (STATE_PLATE_RE.test(normalized)) {
    return {
      valid: true,
      normalized,
      formatLabel: 'Valid Indian State/UT Plate',
      error: null,
    }
  }
  if (BH_PLATE_RE.test(normalized)) {
    return {
      valid: true,
      normalized,
      formatLabel: 'Valid Bharat (BH) National Plate',
      error: null,
    }
  }
  return {
    valid: false,
    normalized,
    formatLabel: null,
    error: 'Invalid Indian plate sequence. Use formats like KL07AB1234, DL1CAB1234, or 23BH1234AB.',
  }
}
