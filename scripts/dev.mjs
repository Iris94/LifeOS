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
//
// Every child is wrapped by scripts/supervisor.py, which kills the
// child's whole tree when THIS process dies for any reason. That matters
// on Windows, where npm spawns its script shell detached from the
// console: a terminal Ctrl+C can kill the npm/runner layer without any
// signal reaching this script, and uvicorn/Vite would otherwise stay
// alive as orphans holding ports 8000/5173.

import { spawn, execSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const backendDir = path.join(rootDir, 'backend');
const frontendDir = path.join(rootDir, 'frontend');
const supervisorPath = path.join(rootDir, 'scripts', 'supervisor.py');
const isWindows = process.platform === 'win32';

const argv = process.argv.slice(2);
const backendOnly = argv.includes('--backend-only');
const frontendOnly = argv.includes('--frontend-only');

function venvPython() {
  return path.join(
    backendDir,
    '.venv',
    isWindows ? path.join('Scripts', 'python.exe') : path.join('bin', 'python'),
  );
}

function supervisorPython() {
  const venv = venvPython();
  if (existsSync(venv)) return venv;
  return process.env.PYTHON ?? (isWindows ? 'python' : 'python3');
}

function wrapWithSupervisor(innerCommand, innerArgs) {
  return {
    command: supervisorPython(),
    args: [supervisorPath, String(process.pid), '--', innerCommand, ...innerArgs],
  };
}

function backendCommand() {
  const uvicornArgs = ['app.main:app', '--reload', '--port', '8000'];
  const venvUvicorn = path.join(
    backendDir,
    '.venv',
    isWindows ? path.join('Scripts', 'uvicorn.exe') : path.join('bin', 'uvicorn'),
  );
  if (existsSync(venvUvicorn)) {
    return wrapWithSupervisor(venvUvicorn, uvicornArgs);
  }
  const python = process.env.PYTHON ?? (isWindows ? 'python' : 'python3');
  console.warn(
    `[dev] backend/.venv not found — falling back to "${python} -m uvicorn". ` +
      'If deps are missing, create the venv first (see AGENTS.md "First run").',
  );
  return wrapWithSupervisor(python, ['-m', 'uvicorn', ...uvicornArgs]);
}

function frontendCommand() {
  // Spawn Vite directly with node (same entry point as the frontend
  // "dev" script, which is just `vite`) to avoid the extra cmd/npm shell
  // layer that swallows Ctrl+C on Windows. Fall back to `npm run dev`
  // if node_modules is not installed yet.
  const viteBin = path.join(frontendDir, 'node_modules', 'vite', 'bin', 'vite.js');
  if (existsSync(viteBin)) {
    return wrapWithSupervisor(process.execPath, [viteBin]);
  }
  if (isWindows) {
    return wrapWithSupervisor('cmd', ['/c', 'npm', 'run', 'dev']);
  }
  return wrapWithSupervisor('npm', ['run', 'dev']);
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
    // Terminate the whole tree (supervisor -> uvicorn reloader -> worker,
    // supervisor -> vite), otherwise grandchildren keep ports 5173/8000.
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

function start(name, { command, args: cmdArgs, cwd, stdin = false }) {
  const child = spawn(command, cmdArgs, {
    cwd,
    shell: false,
    stdio: ['pipe', 'pipe', 'pipe'],
    windowsHide: true,
    // Detached is load-bearing: libuv puts non-detached children in a
    // Windows Job Object with kill-on-job-close, so when this runner is
    // terminated the kernel kills the supervisor instantly — before it
    // can stop its own child (verified empirically). Detached children
    // break out of that job, survive long enough to notice our death,
    // and clean up their subtree. On Linux detached just means a new
    // session; the supervisor's PDEATHSIG/polling still applies.
    detached: true,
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

// First Ctrl+C/SIGTERM: graceful shutdown. Second one: kill everything
// right now and exit (the supervisors also clean up if this process is
// terminated without ever running a handler).
let signalCount = 0;
function onSignal(signal) {
  signalCount += 1;
  const code = signal === 'SIGINT' || signal === 'SIGBREAK' ? 130 : 143;
  if (signalCount > 1) {
    for (const child of children) killTree(child);
    process.exit(code);
  }
  console.log('\n[dev] stopping...');
  shutdown(code);
}
for (const signal of ['SIGINT', 'SIGTERM', ...(isWindows ? ['SIGBREAK'] : [])]) {
  process.on(signal, onSignal);
}

// Last-resort synchronous cleanup on any normal exit path.
process.on('exit', () => {
  for (const child of children) killTree(child);
});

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
