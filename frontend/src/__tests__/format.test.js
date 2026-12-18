import { authorName, excerpt, kes, paragraphs, plural, readingMinutes, thumb } from '../lib/format'

describe('format helpers', () => {
  it('splits paragraphs on blank lines and drops empties', () => {
    expect(paragraphs('One.\n\nTwo.\n\n\n  \nThree.')).toEqual(['One.', 'Two.', 'Three.'])
  })

  it('estimates reading time with a one minute floor', () => {
    expect(readingMinutes('word '.repeat(5))).toBe(1)
    expect(readingMinutes('word '.repeat(660))).toBe(3)
  })

  it('cuts excerpts at a word boundary and adds an ellipsis only when cut', () => {
    expect(excerpt('Short text.', 50)).toBe('Short text.')
    const cut = excerpt('The quick brown fox jumps over the lazy dog again and again', 25)
    expect(cut.endsWith('…')).toBe(true)
    expect(cut.length).toBeLessThanOrEqual(26)
    expect(cut).not.toMatch(/\s…$/)
  })

  it('names authors and pluralises', () => {
    expect(authorName({ first_name: 'Ada', last_name: 'Lovelace' })).toBe('Ada Lovelace')
    expect(authorName(undefined)).toBe('Staff')
    expect(plural(1, 'comment')).toBe('1 comment')
    expect(plural(3, 'comment')).toBe('3 comments')
  })

  it('formats money and thumbnails', () => {
    expect(kes(1500)).toMatch(/^KES 1.500$/)
    expect(thumb('https://x/c_fill,h_450,w_800/a.jpg')).toBe('https://x/c_fill,h_225,w_300/a.jpg')
  })
})
