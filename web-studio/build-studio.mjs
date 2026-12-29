import { existsSync } from 'node:fs'
import { mkdir, mkdtemp, rename } from 'node:fs/promises'
import { build } from 'vite'

// Package only this build's chunks. Keep the preceding output outside the Python package.
const target = '../src/agl/server/static'
await mkdir('../build', { recursive: true })
const stage = await mkdtemp('../build/studio-')
const output = stage + '/static'
await build({ build: { outDir: output } })
await mkdir('../src/agl/server', { recursive: true })
if (existsSync(target)) await rename(target, stage + '/previous')
await rename(output, target)
