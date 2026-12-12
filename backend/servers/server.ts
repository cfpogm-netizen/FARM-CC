import 'dotenv/config';
import express from 'express';
import type { Request, Response } from 'express';
import { spawn, spawnSync, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT || 3000);
const PY_PORT = Number(process.env.PY_BACKEND_PORT || 8765);
const ROOT_DIR = path.resolve(__dirname, '..', '..');
const STATIC_DIR = path.join(ROOT_DIR, 'frontend');
const DATA_DIR = path.join(ROOT_DIR, 'Data');
const DB_PATH =
  process.env.ANIMALS_FARM_DB ||
  process.env.GESTION_TROUPEAU_DB ||
  path.join(DATA_DIR, 'animals_farm.db');

fs.mkdirSync(DATA_DIR, { recursive: true });
const legacyTroupeau = path.join(DATA_DIR, 'troupeau.db');
if (!fs.existsSync(DB_PATH) && fs.existsSync(legacyTroupeau)) {
  try {
    fs.copyFileSync(legacyTroupeau, DB_PATH);
  } catch (err) {
    console.warn('Could not pre-copy legacy troupeau.db:', err);
  }
}

function ensureVendorBundles(): void {
  const vendorDir = path.join(STATIC_DIR, 'assets', 'vendor');
  fs.mkdirSync(vendorDir, { recursive: true });
  const bundles = [
    {
      entry: path.join(ROOT_DIR, 'src', 'milk-trends', 'MilkTrendsChart.tsx'),
      out: path.join(vendorDir, 'milk-trends.js'),
    },
    {
      entry: path.join(ROOT_DIR, 'src', 'qr-scanner', 'EarTagQr.tsx'),
      out: path.join(vendorDir, 'qr-tools.js'),
    },
    {
      entry: path.join(ROOT_DIR, 'src', 'pdf-export', 'PdfExport.ts'),
      out: path.join(vendorDir, 'pdf-export.js'),
    },
    {
      entry: path.join(ROOT_DIR, 'src', 'farm-map', 'FarmMapPicker.tsx'),
      out: path.join(vendorDir, 'farm-map.js'),
    },
  ];
  const esbuildBin = path.join(ROOT_DIR, 'node_modules', '.bin', 'esbuild');
  for (const b of bundles) {
    if (!fs.existsSync(b.entry)) continue;
    const needBuild =
      !fs.existsSync(b.out) ||
      fs.statSync(b.out).size === 0 ||
      fs.statSync(b.entry).mtimeMs > fs.statSync(b.out).mtimeMs;
    if (!needBuild) continue;
    if (!fs.existsSync(esbuildBin)) {
      console.warn(`Missing bundle ${path.basename(b.out)} and esbuild binary not found.`);
      continue;
    }
    const res = spawnSync(
      esbuildBin,
      [b.entry, '--bundle', '--format=iife', '--target=chrome83', '--minify', `--outfile=${b.out}`],
      { cwd: ROOT_DIR, stdio: 'inherit' },
    );
    if (res.status !== 0) {
      throw new Error(`Failed to bundle ${path.basename(b.out)} (exit ${res.status})`);
    }
  }
}

ensureVendorBundles();

let pyProc: ChildProcess | null = null;
let readyPromise: Promise<void> | null = null;
let shuttingDown = false;

function pingBackend(): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.request(
      {
        hostname: '127.0.0.1',
        port: PY_PORT,
        path: '/api/ping',
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Content-Length': 2 },
        timeout: 1000,
      },
      (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      },
    );
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
    req.write('[]');
    req.end();
  });
}

function resolvePythonBinary(): string | null {
  const candidates = [
    process.env.PYTHON_BIN,
    'python3',
    '/usr/bin/python3',
    '/usr/local/bin/python3',
    'python',
  ].filter((v): v is string => Boolean(v && v.trim()));

  for (const bin of candidates) {
    try {
      const probe = spawnSync(bin, ['--version'], { stdio: 'ignore', timeout: 2000 });
      if (!probe.error && probe.status === 0) {
        return bin;
      }
    } catch {
      // Try next candidate
    }
  }
  return null;
}

async function waitForBackend(
  timeoutMs = 15000,
  abortSignal?: { failed: boolean; reason?: string },
): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (abortSignal?.failed) {
      throw new Error(abortSignal.reason || 'Python backend failed to start.');
    }
    if (await pingBackend()) return;
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error('Python backend failed to become ready in time.');
}

function startPythonBackend(): Promise<void> {
  if (readyPromise) return readyPromise;

  const initPromise = (async () => {
    if (await pingBackend()) {
      return;
    }

    const pythonBin = resolvePythonBinary();
    if (!pythonBin) {
      throw new Error('Python 3 runtime not found (python3 binary is unavailable in this environment).');
    }

    const state: { failed: boolean; reason?: string } = { failed: false };
    const pythonPath = [ROOT_DIR, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter);
    const child = spawn(
      pythonBin,
      ['-u', '-m', 'backend.servers.dev_server', '--port', String(PY_PORT), '--db', DB_PATH],
      {
        cwd: ROOT_DIR,
        env: { ...process.env, PYTHONPATH: pythonPath },
        stdio: ['ignore', 'pipe', 'pipe'],
      },
    );
    pyProc = child;

  child.on('error', (err) => {
    state.failed = true;
    state.reason = `Failed to spawn Python backend (${pythonBin}): ${err.message}`;
    if (pyProc === child) {
      pyProc = null;
      readyPromise = null;
    }
    console.error(state.reason);
  });

  child.stdout?.on('data', (chunk: Buffer) => {
    process.stdout.write(`[py] ${chunk.toString()}`);
  });
  child.stderr?.on('data', (chunk: Buffer) => {
    process.stderr.write(`[py] ${chunk.toString()}`);
  });
  child.on('exit', (code, signal) => {
    if (!state.failed) {
      state.failed = true;
      state.reason = `Python backend exited early (code=${code}, signal=${signal}).`;
    }
    if (pyProc === child) {
      pyProc = null;
      readyPromise = null;
    }
    if (!shuttingDown) {
      console.error(`Python backend exited (code=${code}, signal=${signal}). Restarting on next request.`);
    }
  });

    await waitForBackend(15000, state);
  })();

  readyPromise = initPromise.catch((err) => {
    readyPromise = null;
    throw err;
  });
  return readyPromise;
}

const app = express();

app.get('/frontend/ui_preload/:file', (req: Request, res: Response) => {
  const fname = String(req.params.file || '');
  if (!/^[a-z0-9_.-]+\.(js|css|json)$/i.test(fname)) {
    res.status(404).type('text/plain').send('not found');
    return;
  }
  const base = path.resolve(ROOT_DIR, 'frontend', 'ui_preload');
  const target = path.resolve(base, fname);
  if (!target.startsWith(base + path.sep) || !fs.existsSync(target) || !fs.statSync(target).isFile()) {
    res.status(404).type('text/plain').send('not found');
    return;
  }
  res.sendFile(target);
});

app.get('/backend/code_preload/helpers.js', (_req: Request, res: Response) => {
  const target = path.resolve(ROOT_DIR, 'backend', 'code_preload', 'helpers.js');
  if (!fs.existsSync(target) || !fs.statSync(target).isFile()) {
    res.status(404).type('text/plain').send('not found');
    return;
  }
  res.sendFile(target);
});

app.use(express.static(STATIC_DIR, { index: 'index.html' }));

function resolveMapsApiKey(): string {
  return (process.env.VITE_GOOGLE_MAPS_API_KEY || process.env.GOOGLE_MAPS_API_KEY || '').trim();
}

app.get('/api/maps-config', (_req: Request, res: Response) => {
  res.setHeader('Cache-Control', 'no-store');
  res.json({ ok: true, apiKey: resolveMapsApiKey() });
});

function extractClientIp(req: Request): string {
  const fwd = req.headers['x-forwarded-for'];
  const raw = Array.isArray(fwd) ? fwd[0] : String(fwd || req.socket.remoteAddress || '');
  const first = raw.split(',')[0].trim().replace(/^::ffff:/, '');
  if (!first || first === '127.0.0.1' || first === '::1') return '';
  return /^[0-9a-fA-F:.]+$/.test(first) ? first : '';
}

app.post('/api/geolocate', async (req: Request, res: Response) => {
  res.setHeader('Cache-Control', 'no-store');
  const apiKey = resolveMapsApiKey();
  if (apiKey) {
    try {
      const response = await fetch(
        `https://www.googleapis.com/geolocation/v1/geolocate?key=${encodeURIComponent(apiKey)}`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Goog-Maps-Solution-ID': 'gmp_mcp_codeassist_v1_aistudio',
          },
          body: JSON.stringify({ considerIp: true }),
        },
      );
      const payload = (await response.json()) as {
        location?: { lat?: number; lng?: number };
        accuracy?: number;
        error?: { code?: number; message?: string; status?: string };
      };
      if (response.status === 429 || payload.error?.status === 'RESOURCE_EXHAUSTED') {
        res.status(429).json({
          ok: false,
          status: payload.error?.status || 'RESOURCE_EXHAUSTED',
          error: payload.error?.message || 'Google Maps Platform quota exceeded.',
        });
        return;
      }
      if (response.ok && payload.location && typeof payload.location.lat === 'number' && typeof payload.location.lng === 'number') {
        res.json({
          ok: true,
          location: {
            lat: Number(payload.location.lat),
            lng: Number(payload.location.lng),
          },
          accuracy: typeof payload.accuracy === 'number' ? payload.accuracy : null,
        });
        return;
      }
    } catch {
      // Fall through to IP geolocation fallback
    }
  }

  try {
    const clientIp = extractClientIp(req);
    const ipUrl = clientIp ? `https://ipwho.is/${encodeURIComponent(clientIp)}` : 'https://ipwho.is/';
    const ipRes = await fetch(ipUrl);
    const ipData = (await ipRes.json()) as {
      success?: boolean;
      latitude?: number;
      longitude?: number;
      message?: string;
    };
    if (!ipRes.ok || !ipData.success || typeof ipData.latitude !== 'number' || typeof ipData.longitude !== 'number') {
      res.status(502).json({
        ok: false,
        error: ipData.message || 'Geolocation lookup failed.',
      });
      return;
    }
    res.json({
      ok: true,
      location: {
        lat: Number(ipData.latitude),
        lng: Number(ipData.longitude),
      },
      accuracy: 5000,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Network error during geolocation.';
    res.status(502).json({ ok: false, error: message });
  }
});

function readRequestBody(req: Request): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on('data', (chunk: Buffer) => chunks.push(chunk));
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

app.post('/api/:method', async (req: Request, res: Response) => {
  let body: Buffer;
  try {
    const [rawBody] = await Promise.all([readRequestBody(req), startPythonBackend()]);
    body = rawBody;
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Backend unavailable';
    if (!res.headersSent) {
      res.status(503).json({ ok: false, error: message, code: 'backend_unavailable' });
    }
    return;
  }

  const proxyReq = http.request(
    {
      hostname: '127.0.0.1',
      port: PY_PORT,
      path: req.originalUrl,
      method: 'POST',
      headers: {
        'Content-Type': req.headers['content-type'] || 'application/json',
        'Content-Length': body.length,
      },
    },
    (proxyRes) => {
      res.status(proxyRes.statusCode || 200);
      const contentType = proxyRes.headers['content-type'];
      if (contentType) res.setHeader('Content-Type', contentType);
      res.setHeader('Cache-Control', 'no-store');
      proxyRes.pipe(res);
    },
  );
  proxyReq.on('error', (err) => {
    readyPromise = null;
    if (!res.headersSent) {
      res.status(502).json({ ok: false, error: err.message, code: 'proxy_error' });
    }
  });
  proxyReq.write(body);
  proxyReq.end();
});

app.use((req: Request, res: Response, next) => {
  if (req.method !== 'GET' || req.path.startsWith('/api/') || path.extname(req.path)) {
    next();
    return;
  }
  res.sendFile(path.join(STATIC_DIR, 'index.html'));
});

function cleanup() {
  shuttingDown = true;
  if (pyProc) {
    pyProc.kill('SIGTERM');
    pyProc = null;
  }
}

process.on('SIGINT', () => {
  cleanup();
  process.exit(0);
});
process.on('SIGTERM', () => {
  cleanup();
  process.exit(0);
});

startPythonBackend().catch((err) => {
  console.error('Initial Python backend startup failed:', err);
});

app.listen(PORT, '0.0.0.0', () => {
  console.log(`Animals farm running on http://0.0.0.0:${PORT}`);
});
