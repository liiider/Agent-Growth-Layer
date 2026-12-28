import { defineConfig } from 'vite'

export default defineConfig({
  build: {
    outDir: '../src/agl/server/static',
    license: { fileName: 'assets/third-party-licenses.md' },
    emptyOutDir: false,
    rollupOptions: {
      output: {
        entryFileNames: 'assets/studio.js',
        assetFileNames: 'assets/[name][extname]',
      },
    },
  },
})
