import { defineConfig } from 'vite'

export default defineConfig({
  build: {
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
