import { defineConfig } from 'vite'

export default defineConfig({
  build: {
    outDir: '../src/agl/server/static',
    emptyOutDir: false,
    rollupOptions: {
      output: {
        entryFileNames: 'assets/studio.js',
        assetFileNames: 'assets/[name][extname]',
      },
    },
  },
})
