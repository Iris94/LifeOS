#!/usr/bin/env node
// LifeOS dev runner (repo root): starts the FastAPI backend and/or the
// Vite frontend with one command, identically on Windows and Linux.
//
//   npm run dev        backend (uvicorn :8000) + frontend (Vite :5173)
//   npm run server     backend only
//
// The backend runs from backend/.venv when it exists (bin/ on Linux,
// Scripts/ on Windows); otherwise it falls back to `python -m uvicorn`
// (deps must then be installed in that interpreter). Stopping this
// process (Ctrl+C, or either child exiting) stops the other one too.

import { spawn, execSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const backendDir = path.join(rootDir, 'backend');
const frontendDir = path.join(rootDir, 'frontend');
const isWindows = process.platform === 'win32';

const argv = process.argv.slice(2);
const backendOnly = argv.includes('--backend-only');
const frontendOnly = argv.includes('--frontend-only');

function backendCommand() {
  const uvicornArgs = ['app.main:app', '--reload', '--port', '8000'];
  const venvUvicorn = path.join(
    backendDir,
    '.venv',
    isWindows ? path.join('Scripts', 'uvicorn.exe') : path.join('bin', 'uvicorn'),
  );
  if (existsSync(venvUvicorn)) {
    return { command: venvUvicorn, args: uvicornArgs };
  }
  const python = process.env.PYTHON ?? (isWindows ? 'python' : 'python3');
  console.warn(
    `[dev] backend/.venv not found — falling back to "${python} -m uvicorn". ` +
      'If deps are missing, create the venv first (see AGENTS.md "First run").',
  );
  return { command: python, args: ['-m', 'uvicorn', ...uvicornArgs] };
}

function frontendCommand() {
  // npm is a .cmd shim on Windows, which needs a shell to spawn.
  if (isWindows) {
    return { command: 'npm run dev', args: [], shell: true };
  }
  return { command: 'npm', args: ['run', 'dev'], shell: false };
}

function prefixStream(stream, prefix) {
  let buffer = '';
  stream.setEncoding('utf8');
  stream.on('data', (chunk) => {
    buffer += chunk;
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';
    for (const line of lines) {
      process.stdout.write(`[${prefix}] ${line}\n`);
    }
  });
  stream.on('end', () => {
    if (buffer) process.stdout.write(`[${prefix}] ${buffer}\n`);
    buffer = '';
  });
}

const children = new Set();
let shuttingDown = false;
let finalCode = 0;

function killTree(child, signal = 'SIGTERM') {
  if (!child.pid || child.exitCode !== null) return;
  if (isWindows) {
    // Terminate the whole tree (npm -> vite, uvicorn reloader -> worker),
    // otherwise grandchildren keep holding ports 5173/8000.
    try {
      execSync(`taskkill /PID ${child.pid} /T /F`, { stdio: 'ignore' });
    } catch {
      // already gone
    }
    return;
  }
  try {
    child.kill(signal);
  } catch {
    // already gone
  }
}

function shutdown(code) {
  if (shuttingDown) return;
  shuttingDown = true;
  finalCode = code;
  for (const child of children) killTree(child);
  if (children.size === 0) process.exit(finalCode);
  // Hard stop if anything refuses to die.
  setTimeout(() => process.exit(finalCode), 3000).unref();
}

function start(name, { command, args: cmdArgs, shell = false, cwd, stdin = false }) {
  const child = spawn(command, cmdArgs, {
    cwd,
    shell,
    stdio: ['pipe', 'pipe', 'pipe'],
    windowsHide: true,
  });
  children.add(child);
  prefixStream(child.stdout, name);
  prefixStream(child.stderr, name);
  if (stdin && child.stdin) {
    process.stdin.pipe(child.stdin);
  }

  child.on('error', (err) => {
    console.error(`[dev] ${name} failed to start: ${err.message}`);
    shutdown(1);
  });
  child.on('exit', (code, signal) => {
    children.delete(child);
    if (!shuttingDown) {
      const failed = signal ? 1 : (code ?? 1);
      console.error(
        `[dev] ${name} exited (${signal ?? code}) — stopping the other process.`,
      );
      shutdown(failed);
      return;
    }
    if (children.size === 0) process.exit(finalCode);
  });
  return child;
}

for (const signal of ['SIGINT', 'SIGTERM', ...(isWindows ? ['SIGBREAK'] : [])]) {
  process.once(signal, () => {
    console.log('\n[dev] stopping...');
    shutdown(signal === 'SIGINT' ? 130 : 143);
  });
}

if (!backendOnly && !existsSync(path.join(frontendDir, 'node_modules'))) {
  console.warn(
    '[dev] frontend/node_modules missing — run: cd frontend && npm install',
  );
}

if (!frontendOnly) {
  start('backend', { ...backendCommand(), cwd: backendDir });
}
if (!backendOnly) {
  start('frontend', { ...frontendCommand(), cwd: frontendDir, stdin: true });
}

console.log('[dev] App: http://localhost:5173  API: http://localhost:8000/health');
console.log('[dev] Ctrl+C stops everything.');
