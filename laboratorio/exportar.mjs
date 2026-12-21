// Gera uma prévia privada para o navegador sem passar pelo servidor ou pelos templates do usuário.
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync, mkdirSync, renameSync, rmSync, mkdtempSync, realpathSync } from 'node:fs'
import { homedir } from 'node:os'
import { join, isAbsolute } from 'node:path'
import { fileURLToPath } from 'node:url'

export const styles = ['tonal-spot', 'expressive', 'vibrant', 'fidelity', 'content', 'rainbow', 'neutral', 'fruit-salad', 'monochrome']
const keys = ['primary','secondary','tertiary','primary_container','on_primary','on_surface','surface','surface_container_highest','source_color']
const config = fileURLToPath(new URL('matugen.toml', import.meta.url))

function palette(colors) {
    return Object.fromEntries(keys.map(key => {
        const hex = colors[key]
        if (typeof hex !== 'string' || !/^#[a-fA-F0-9]{6}$/.test(hex)) throw Error('Paleta incompleta.')
        return [key, hex.toLowerCase()]
    }))
}

// Sixth CLI argument wins when it is light/dark; otherwise the settings draft
// decides (settingsTone), falling back to dark for legacy callers.
export function toneOf(tone, settings) {
    if (tone === 'light' || tone === 'dark') return tone
    try {
        const parsed = JSON.parse(settings)
        if (parsed && typeof parsed === 'object' && (parsed.settingsTone === 'light' || parsed.settingsTone === 'dark'))
            return parsed.settingsTone
    } catch {}
    return 'dark'
}

export function extract(file, style, mode) {
    const tone = mode === 'light' ? 'light' : 'dark'
    const raw = execFileSync('matugen', ['--dry-run', '-c', config, '--source-color-index', '0',
        '--mode', tone, '--type', 'scheme-' + style, '--json', 'hex', 'image', file],
        {encoding: 'utf8', timeout: 15000, maxBuffer: 4 << 20, stdio: ['ignore', 'pipe', 'pipe']})
    const {colors} = JSON.parse(raw)
    return palette(Object.fromEntries(keys.map(k => [k, colors?.[k]?.[tone]?.color])))
}

function mimeOf(data) {
    if (data.subarray(0, 8).toString('hex') === '89504e470d0a1a0a') return 'png'
    if (data.subarray(0, 3).toString('hex') === 'ffd8ff') return 'jpeg'
    if (data.subarray(0, 4).toString() === 'RIFF' && data.subarray(8, 12).toString() === 'WEBP') return 'webp'
    throw Error('Formato de imagem inválido.')
}

export function build([file, style, mode, current, settings = '{}', tone = '']) {
    if (!file || !styles.includes(style) || !['auto','fixa'].includes(mode))
        throw Error('Confira a imagem e o estilo.')
    const path = realpathSync(file)
    const data = readFileSync(path)
    const mime = mimeOf(data)
    const base = readFileSync(new URL('../dashboard.html', import.meta.url), 'utf8')
    if (!base.includes('<!-- wallpaper-slot -->') || !base.includes('const nativeSeed=null;'))
        throw Error('Falta a base do Dashboard.')
    const hold = palette(JSON.parse(current))
    const jay = JSON.parse(settings)
    const paletteTone = toneOf(tone, settings)
    const schemes = Object.fromEntries(styles.map(k => [k, extract(path, k, paletteTone)]))
    const seed = { style, follow: mode === 'auto', hold, schemes, jay }
    seed.id = createHash('sha256').update(data).update(JSON.stringify(seed)).digest('hex').slice(0, 16)
    const source = '<img id="mine" alt="" hidden src="data:image/' + mime + ';base64,' + data.toString('base64') + '">'
    const html = base.replace('<!-- wallpaper-slot -->', () => source)
        .replace('const nativeSeed=null;', () => 'const nativeSeed=' + JSON.stringify(seed).replaceAll('<', '\\u003c') + ';')
    const home = process.env.XDG_CACHE_HOME || ''
    const folder = join(isAbsolute(home) ? home : join(homedir(), '.cache'), 'ananta', 'preview')
    mkdirSync(folder, {recursive: true, mode: 0o700})
    const next = mkdtempSync(join(folder, '.export-'))
    const destination = join(folder, 'dashboard.html')
    try {
        writeFileSync(join(next,'dashboard.html'), html, {mode: 0o600})
        renameSync(join(next,'dashboard.html'), destination)
    } finally {
        rmSync(next, {recursive: true, force: true})
    }
    console.log(destination)
}

function invokedDirectly() {
    try {
        return !!process.argv[1] && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))
    } catch {
        return false
    }
}

if (invokedDirectly()) {
    try { build(process.argv.slice(2)) }
    catch (err) {
        console.error('Falha ao gerar o Dashboard.', err.code || err.message.split('\n')[0])
        process.exitCode = 1
    }
}
