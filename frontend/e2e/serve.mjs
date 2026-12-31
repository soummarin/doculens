// Starts the API and the worker for the end-to-end tests, on a data folder that is emptied first.
//   node serve.mjs <port> <folder> [--keep] [--offline]
// --keep leaves the folder as it is, as when the application is started again.
// --offline has macOS refuse every connection that is not to this computer.
import { spawn, spawnSync } from 'node:child_process'
import { existsSync, rmSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const LOCAL_ONLY = '(version 1)(allow default)(deny network-outbound (remote ip))(allow network-outbound (remote ip "localhost:*"))'
const here = path.dirname(fileURLToPath(import.meta.url))
const backend = path.join(here, '..', '..', 'backend')
const python = path.join(backend, '.venv', 'bin', 'python')
const port = process.argv[2] ?? '8100'
const data = path.join(here, '.data', process.argv[3] ?? 'shared')

if (!existsSync(path.join(here, '..', 'dist', 'index.html'))) {
  console.error('The interface has not been built. Run "npm run build" first.')
  process.exit(1)
}

const flags = process.argv.slice(4)
if (!flags.includes('--keep')) rmSync(data, { recursive: true, force: true })
// Several workers read scans at the same time here, so each gets one thread.
const env = { OMP_THREAD_LIMIT: '1', ...process.env, DOCULENS_DATA_DIR: data, DOCULENS_PORT: port, DOCULENS_DATABASE_URL: '' }
const options = { cwd: backend, env, stdio: ['ignore', 'ignore', 'inherit'] }

const migrated = spawnSync(python, ['-m', 'alembic', 'upgrade', 'head'], { ...options, stdio: ['ignore', 'ignore', 'pipe'] })
if (migrated.status !== 0) {
  console.error(String(migrated.stderr))
  process.exit(1)
}

const run = (...args) =>
  flags.includes('--offline') ? spawn('sandbox-exec', ['-p', LOCAL_ONLY, python, ...args], options) : spawn(python, args, options)
const children = [run('-m', 'uvicorn', 'app.main:app', '--port', port, '--log-level', 'warning'), run('-m', 'app.workers')]
const stop = () => {
  children.forEach((child) => child.kill('SIGTERM'))
  setTimeout(() => process.exit(0), 1500)
}
process.on('SIGTERM', stop)
process.on('SIGINT', stop)
children.forEach((child) => child.on('exit', (code) => code && process.exit(code)))
