// The same file runs on Pages, in the demo container and directly from disk.
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { build } from 'vite'

const bundles = await build({
  configFile: false,
  publicDir: false,
  define: { 'process.env.NODE_ENV': '"production"' },
  build: {
    lib: { entry: 'src/demo/main.tsx', name: 'StudioDemo', formats: ['iife'] },
    cssCodeSplit: false,
    write: false,
  },
})
const files = [bundles].flat().flatMap(({ output }) => output)
const entry = files.find((file) => file.type === 'chunk' && file.isEntry)
const style = files.find((file) => file.fileName.endsWith('.css'))
if (files.length !== 2 || !entry || !style) {
  throw new Error('The offline sample requires one script and one stylesheet')
}

const script = entry.code
  .replace(/<\/script/gi, '<\\/script')
  .replaceAll('\r\n', '\n')
const css = style.source.toString().replaceAll('\r\n', '\n')
function integrity(text) {
  return "'sha256-" + createHash('sha256').update(text).digest('base64') + "'"
}
const policy = [
  "default-src 'none'",
  "base-uri 'none'",
  "form-action 'none'",
  "connect-src 'none'",
  'script-src ' + integrity(script),
  'style-src ' + integrity(css),
].join('; ')

const root = '../src/agl/server/sample'
await mkdir(root, { recursive: true })
await writeFile(
  root + '/index.html',
  `<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta http-equiv="Content-Security-Policy" content="${policy}" />
    <meta name="referrer" content="no-referrer" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="color-scheme" content="light" />
    <title>AGL Studio · 示例工作区</title>
    <style>${css}</style>
  </head>
  <body>
    <div id="app"></div>
    <script>${script}</script>
  </body>
</html>
`,
)
