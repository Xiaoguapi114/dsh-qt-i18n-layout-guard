/**
 * Host half of the `dsh-qt-i18n-layout-guard` bundle.
 *
 * The package ships the `qt-i18n-layout-guard` agent skill under `assets/` and
 * registers it on `ctx.skills` as a packaged skill provider. The skill catalog
 * lists its one summary; full instructions load on demand, with the asset
 * directory as the resource base so the `references/`, `scripts/` and
 * `examples/` paths inside the skill resolve after it loads.
 *
 * This module imports no `@deepseek-ai/*` package on purpose: it uses only the
 * public `ctx.skills.registerProvider` contract, so the bundle stays
 * installable across DSH releases that keep the skill registry stable.
 */
import { readFile } from 'node:fs/promises'
import { join, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

/** Cordis plugin identity. */
export const name = 'qt-i18n-layout-guard'

/** The skill registry must exist before this plugin activates. */
export const inject = ['skills']

/** Skill name published to the registry; also the user-invocable `/` name. */
const SKILL_NAME = 'qt-i18n-layout-guard'

/** Registry provider label; must stay unique among one profile's providers. */
const PROVIDER_NAME = 'qt-i18n-layout-guard'

/**
 * Precedence rank for packaged skill providers. Matches the public
 * `BUNDLED_SKILL_RANK` (600): project roots (100/200) and user roots
 * (400/500) can override the packaged skill, while it still wins over
 * no other packaged provider of the same name.
 */
const PACKAGED_SKILL_RANK = 600

/** Catalog description used only when `SKILL.md` has no parseable description. */
const FALLBACK_DESCRIPTION =
  'Chinese-canonical Qt Widgets internationalization guard: extract UI keys, validate translations, '
  + 'review runtime language switching, fix truncation and broken words, and add offscreen fit checks.'

/** Absolute root of the packaged skill body. */
const ASSET_ROOT = fileURLToPath(new URL('./assets/', import.meta.url))
/** Directory holding `SKILL.md` and every resource the skill references. */
const SKILL_DIRECTORY = join(ASSET_ROOT, SKILL_NAME)
/** Entry file the Host reads; its frontmatter feeds the catalog summary. */
const SKILL_FILE = join(SKILL_DIRECTORY, 'SKILL.md')

/**
 * Register the packaged skill on the skill registry.
 *
 * Discovery reads `SKILL.md` for the catalog summary, and loading reads it
 * again for the full instructions. A missing or invalid file is reported once
 * through the logger; a transient read error leaves discovery incomplete so
 * the registry retries it on a later request.
 * @param ctx - Context carrying the skill registry.
 */
export function apply(ctx) {
  const reportedFailures = new Set()

  /**
   * Report one distinct failure, so a permanently broken file does not warn
   * on every catalog rebuild.
   * @param error - failure raised by reading or parsing `SKILL.md`.
   */
  function reportFailure(error) {
    const message = error instanceof Error ? error.message : String(error)
    if (reportedFailures.has(message)) return
    reportedFailures.add(message)
    ctx.logger.warn(`qt-i18n-layout-guard: skill "${SKILL_NAME}" is unavailable: ${message}`)
  }

  /**
   * Read and parse the packaged skill body.
   * @param signal - cancels a read that outlives its discovery request.
   * @returns the catalog description and the instruction body without frontmatter.
   */
  async function readSkill(signal) {
    const raw = await readFile(SKILL_FILE, { encoding: 'utf8', signal })
    const skill = parseSkillDocument(raw)
    reportedFailures.clear()
    return skill
  }

  ctx.skills.registerProvider((control) => ({
    name: PROVIDER_NAME,
    async list(options) {
      try {
        const skill = await readSkill(options?.signal)
        return {
          candidates: [{
            name: SKILL_NAME,
            description: skill.description,
            invocation: { modelInvocable: true, userInvocable: true },
            source: 'custom',
            provider: PROVIDER_NAME,
            rank: PACKAGED_SKILL_RANK,
            resourceBase: { kind: 'directory', path: toPosixPath(SKILL_DIRECTORY) },
            locator: SKILL_FILE,
          }],
          complete: true,
        }
      } catch (error) {
        if (options?.signal?.aborted === true) throw error
        const persistent = isPersistentReadFailure(error)
        reportFailure(error)
        return { candidates: [], complete: persistent }
      }
    },
    async get(candidate, options) {
      try {
        const skill = await readSkill(options?.signal)
        const { rank: _rank, locator: _locator, ...summary } = candidate
        return {
          ...summary,
          description: skill.description,
          path: toPosixPath(SKILL_FILE),
          content: skill.content,
        }
      } catch (error) {
        if (options?.signal?.aborted === true) throw error
        if (!isPersistentReadFailure(error)) {
          reportFailure(error)
          throw error
        }
        reportFailure(error)
        control.invalidate()
        return undefined
      }
    },
  }))
}

/**
 * Split `SKILL.md` into its catalog description and instruction body.
 * @param raw - complete file contents.
 * @returns the description from YAML frontmatter, or a fallback, and the body.
 */
function parseSkillDocument(raw) {
  const frontmatter = /^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/u.exec(raw)
  if (frontmatter === null) return { description: FALLBACK_DESCRIPTION, content: raw.trim() }
  const description = readDescription(frontmatter[1]) ?? FALLBACK_DESCRIPTION
  return { description, content: raw.slice(frontmatter[0].length).trim() }
}

/**
 * Read a scalar or block-scalar `description:` value from YAML frontmatter.
 *
 * The packaged skill uses a folded block (`>-`); literal blocks, quoted and
 * plain single-line values, and plain multi-line values are handled too so the
 * file can be edited without breaking the catalog entry.
 * @param frontmatter - frontmatter text between the `---` fences.
 * @returns the folded description text, or `undefined` when the key is absent.
 */
function readDescription(frontmatter) {
  const lines = frontmatter.split(/\r?\n/)
  for (let index = 0; index < lines.length; index += 1) {
    const key = /^description:[ \t]*(.*)$/u.exec(lines[index])
    if (key === null) continue
    const inline = key[1].trim()
    const block = []
    for (let next = index + 1; next < lines.length; next += 1) {
      const line = lines[next]
      if (line.trim() === '') {
        block.push('')
        continue
      }
      if (!/^[ \t]/u.test(line)) break
      block.push(line.trim())
    }
    if (inline.startsWith('>')) return foldParagraphs(block)
    if (inline.startsWith('|')) return block.join('\n').trim()
    if (inline.length > 0) {
      const quoted = /^(['"])([\s\S]*)\1$/u.exec(inline)
      return quoted === null ? inline : quoted[2]
    }
    if (block.length > 0) return block.join(' ').replace(/\s+/gu, ' ').trim()
    return undefined
  }
  return undefined
}

/**
 * Join folded block-scalar lines: line breaks inside one paragraph become
 * spaces, blank lines keep paragraph breaks.
 * @param lines - indentation-stripped block lines.
 * @returns the folded text.
 */
function foldParagraphs(lines) {
  const paragraphs = []
  let current = []
  for (const line of lines) {
    if (line === '') {
      if (current.length > 0) {
        paragraphs.push(current.join(' '))
        current = []
      }
      continue
    }
    current.push(line)
  }
  if (current.length > 0) paragraphs.push(current.join(' '))
  return paragraphs.join('\n').trim()
}

/**
 * Whether a read failure stays until the package changes. A missing skill file
 * is persistent; lock, permission or I/O errors are transient and worth
 * retrying on a later discovery request.
 * @param error - failure raised by reading `SKILL.md`.
 * @returns whether discovery may treat the skill as permanently absent.
 */
function isPersistentReadFailure(error) {
  const code = error instanceof Error && 'code' in error ? error.code : undefined
  return code === 'ENOENT' || code === 'ENOTDIR'
}

/**
 * Convert a filesystem path to the forward-slash form the model sees in the
 * resource-base hint.
 * @param path - absolute path.
 * @returns the same path separated by `/`.
 */
function toPosixPath(path) {
  return sep === '/' ? path : path.split(sep).join('/')
}
