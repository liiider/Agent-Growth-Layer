// The same file runs on Pages, in the demo container and directly from disk.
import { createHash } from 'node:crypto'
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import { build } from 'vite'

const bundles = await build({
  configFile: false,
  publicDir: false,
  // Only the portable HTML has to carry its own PDF worker.
  resolve: { alias: { './pdf.worker?worker': './pdf.worker?worker&inline' } },
  define: { 'process.env.NODE_ENV': '"production"' },
  build: {
    lib: { entry: 'src/demo/main.tsx', name: 'StudioDemo', formats: ['iife'] },
    license: { fileName: 'third-party-licenses.md' },
    cssCodeSplit: false,
    write: false,
  },
})
const files = [bundles].flat().flatMap(({ output }) => output)
const entry = files.find((file) => file.type === 'chunk' && file.isEntry)
const style = files.find((file) => file.fileName.endsWith('.css'))
const licenses = files.find(
  (file) => file.fileName === 'third-party-licenses.md',
)
if (files.length !== 3 || !entry || !style || !licenses) {
  throw new Error(
    'The offline sample requires a script, stylesheet and licenses',
  )
}

// Inline worker dependencies are built separately from the page license report.
const pdfNotices = 'node_modules/unpdf/dist/licenses'
const pdfLicenses = await Promise.all(
  (await readdir(pdfNotices))
    .sort()
    .map(
      async (name) =>
        name + '\n' + (await readFile(pdfNotices + '/' + name, 'utf8')),
    ),
)
const documentNotices = [
  'unpdf and PDF.js',
  await readFile('node_modules/unpdf/LICENSE', 'utf8'),
  ...pdfLicenses,
].join('\n')
const assets = '../src/agl/server/static/assets'
await mkdir(assets, { recursive: true })
await writeFile(assets + '/document-licenses.md', documentNotices)
const notices = [
  await readFile('../LICENSE', 'utf8'),
  licenses.source,
  documentNotices,
]
  .join('\n')
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')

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
  'worker-src blob:',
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
    <template id="licenses">${notices}</template>
    <div id="app"></div>
    <script>${script}</script>
  </body>
</html>
`,
)
