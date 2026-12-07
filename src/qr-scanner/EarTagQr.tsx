import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import jsQR from 'jsqr';
import QRCode from 'qrcode';

export interface AnimalSummary {
  id: number;
  kind: 'cow' | 'heifer' | 'calf';
  number: string;
  phase?: string;
  race?: string;
}

interface LookupResult {
  query: string;
  match: AnimalSummary | null;
  candidates: AnimalSummary[];
}

declare global {
  interface Window {
    Bridge?: {
      call: (name: string, ...args: unknown[]) => Promise<unknown>;
      hasHost?: () => boolean;
    };
    GT?: {
      esc: (s: unknown) => string;
      toast: (msg: string, opts?: { error?: boolean }) => void;
      saveFile?: (name: string, mime: string, base64: string) => Promise<void>;
      printDoc?: (title: string, sub: string, bodyHtml: string, landscape?: boolean) => void;
      KIND?: Record<string, string>;
    };
    I18N?: {
      lang: string;
      t: (key: string, vars?: Record<string, string | number>) => string;
    };
    EarTagQR?: {
      openScanner: () => void;
      openTagCard: (animal: AnimalSummary) => void;
      decodeImageFile: (file: Blob) => Promise<string | null>;
    };
  }
}

function tr(key: string, vars?: Record<string, string | number>): string {
  if (typeof window !== 'undefined' && window.I18N?.t) {
    return window.I18N.t(key, vars);
  }
  if (!vars) return key;
  return key.replace(/\{(\w+)\}/g, (_, name) => (vars[name] != null ? String(vars[name]) : ''));
}

function getLang(): 'fr' | 'ar' {
  if (typeof window !== 'undefined' && window.I18N?.lang === 'ar') return 'ar';
  if (typeof document !== 'undefined' && document.documentElement.lang === 'ar') return 'ar';
  return 'fr';
}

function tryDecodeCanvas(
  canvas: HTMLCanvasElement,
  ctx: CanvasRenderingContext2D,
  source: CanvasImageSource,
  srcW: number,
  srcH: number,
  maxDim: number,
): string | null {
  const scale = Math.min(1, maxDim / Math.max(1, srcW, srcH));
  const w = Math.max(1, Math.round(srcW * scale));
  const h = Math.max(1, Math.round(srcH * scale));
  canvas.width = w;
  canvas.height = h;
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(source, 0, 0, w, h);
  const imgData = ctx.getImageData(0, 0, w, h);
  const res = jsQR(imgData.data, w, h, { inversionAttempts: 'attemptBoth' });
  return res && res.data ? res.data : null;
}

export async function decodeImageFile(file: Blob): Promise<string | null> {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error(tr("Impossible de lire cette image.")));
      el.src = url;
    });
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    return (
      tryDecodeCanvas(canvas, ctx, img, img.naturalWidth, img.naturalHeight, 1200) ||
      tryDecodeCanvas(canvas, ctx, img, img.naturalWidth, img.naturalHeight, 640)
    );
  } finally {
    URL.revokeObjectURL(url);
  }
}

interface ScannerModalProps {
  onClose: () => void;
  onNavigateAnimal: (animal: AnimalSummary) => void;
}

const ScannerModal: React.FC<ScannerModalProps> = ({ onClose, onNavigateAnimal }) => {
  const [tab, setTab] = useState<'camera' | 'upload'>('camera');
  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([]);
  const [selectedCameraId, setSelectedCameraId] = useState<string>('');
  const [camStatus, setCamStatus] = useState<'starting' | 'active' | 'error'>('starting');
  const [camError, setCamError] = useState<string>('');
  const [manualCode, setManualCode] = useState<string>('');
  const [lookingUp, setLookingUp] = useState<boolean>(false);
  const [lastCode, setLastCode] = useState<string>('');
  const [notFoundCode, setNotFoundCode] = useState<string>('');
  const [candidates, setCandidates] = useState<AnimalSummary[]>([]);
  const [previewUrl, setPreviewUrl] = useState<string>('');
  const [dragOver, setDragOver] = useState<boolean>(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const previewUrlRef = useRef<string>('');
  const cooldownRef = useRef<{ code: string; until: number }>({ code: '', until: 0 });
  const mountedRef = useRef<boolean>(true);
  const dir = getLang() === 'ar' ? 'rtl' : 'ltr';

  const stopStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          /* ignore */
        }
      });
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      stopStream();
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    };
  }, [stopStream]);

  const handleLookup = useCallback(
    async (rawCode: string, fromCamera = false) => {
      const code = rawCode.trim();
      if (!code || !window.Bridge) return;
      const now = Date.now();
      if (fromCamera && cooldownRef.current.code === code && now < cooldownRef.current.until) {
        return;
      }
      cooldownRef.current = { code, until: now + 2200 };
      setLookingUp(true);
      setLastCode(code);
      setNotFoundCode('');
      setCandidates([]);
      try {
        const res = (await window.Bridge.call('lookup_qr', code)) as LookupResult;
        if (!mountedRef.current) return;
        if (res && res.match) {
          stopStream();
          onNavigateAnimal(res.match);
          return;
        }
        if (res && Array.isArray(res.candidates) && res.candidates.length > 0) {
          setCandidates(res.candidates);
        } else {
          setNotFoundCode(code);
        }
      } catch (err) {
        if (!mountedRef.current) return;
        setNotFoundCode(err instanceof Error ? err.message : code);
      } finally {
        if (mountedRef.current) setLookingUp(false);
      }
    },
    [onNavigateAnimal, stopStream],
  );

  const startCamera = useCallback(async (deviceId?: string) => {
    stopStream();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCamStatus('error');
      setCamError(tr("La caméra n'est pas disponible sur cet appareil. Importez une photo de la boucle ou saisissez le code ci-dessous."));
      return;
    }
    setCamStatus('starting');
    setCamError('');
    try {
      const constraints: MediaStreamConstraints = {
        video: deviceId
          ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      };
      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      if (!mountedRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      try {
        const allDevices = await navigator.mediaDevices.enumerateDevices();
        const vids = allDevices.filter((d) => d.kind === 'videoinput');
        if (mountedRef.current) {
          setCameras(vids);
          const activeTrack = stream.getVideoTracks()[0];
          const activeId = activeTrack?.getSettings?.().deviceId;
          if (activeId) setSelectedCameraId(activeId);
        }
      } catch {
        /* ignore enumerateDevices error */
      }
      if (mountedRef.current) setCamStatus('active');
    } catch (err) {
      if (!mountedRef.current) return;
      const msg = err instanceof Error ? err.name : '';
      setCamStatus('error');
      if (msg === 'NotAllowedError' || msg === 'PermissionDeniedError') {
        setCamError(tr("Accès à la caméra refusé. Autorisez la caméra ou importez une photo de la boucle ci-dessous."));
      } else {
        setCamError(tr("Aucune caméra détectée ou caméra occupée. Importez une photo de la boucle ou utilisez un lecteur USB."));
      }
    }
  }, [stopStream]);

  useEffect(() => {
    if (tab === 'camera') {
      startCamera(selectedCameraId || undefined);
    } else {
      stopStream();
    }
  }, [tab, selectedCameraId, startCamera, stopStream]);

  useEffect(() => {
    if (tab !== 'camera' || camStatus !== 'active') return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      if (cancelled || lookingUp) return;
      const video = videoRef.current;
      if (!video || video.readyState < 2 || !video.videoWidth || !video.videoHeight) return;
      let canvas = canvasRef.current;
      if (!canvas) {
        canvas = document.createElement('canvas');
        canvasRef.current = canvas;
      }
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      const scale = Math.min(1, 720 / Math.max(video.videoWidth, video.videoHeight));
      const w = Math.max(1, Math.round(video.videoWidth * scale));
      const h = Math.max(1, Math.round(video.videoHeight * scale));
      canvas.width = w;
      canvas.height = h;
      ctx.drawImage(video, 0, 0, w, h);
      const imgData = ctx.getImageData(0, 0, w, h);
      const decoded = jsQR(imgData.data, w, h, { inversionAttempts: 'attemptBoth' });
      if (decoded && decoded.data) {
        handleLookup(decoded.data, true);
      }
    }, 150);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [tab, camStatus, lookingUp, handleLookup]);

  const processFile = useCallback(
    async (file: File | Blob) => {
      const nextUrl = URL.createObjectURL(file);
      previewUrlRef.current = nextUrl;
      setPreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return nextUrl;
      });
      setNotFoundCode('');
      setCandidates([]);
      setLookingUp(true);
      try {
        const code = await decodeImageFile(file);
        if (!mountedRef.current) return;
        if (!code) {
          setLookingUp(false);
          setNotFoundCode(tr("Aucun QR code détecté dans cette image."));
          return;
        }
        setManualCode(code);
        await handleLookup(code, false);
      } catch (err) {
        if (!mountedRef.current) return;
        setLookingUp(false);
        setNotFoundCode(err instanceof Error ? err.message : tr("Impossible de lire cette image."));
      }
    },
    [handleLookup],
  );

  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (let i = 0; i < items.length; i += 1) {
        if (items[i].type.startsWith('image/')) {
          const blob = items[i].getAsFile();
          if (blob) {
            setTab('upload');
            processFile(blob);
            e.preventDefault();
            return;
          }
        }
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [processFile]);

  const kindLabel = (k: string) => tr(window.GT?.KIND?.[k] || k);

  return (
    <div className="qr-modal" dir={dir}>
      <div className="dlg-head">
        <h2>{tr('Scanner une boucle QR')}</h2>
        <button type="button" className="btn small ghost" onClick={() => { stopStream(); onClose(); }}>
          {tr('Fermer')}
        </button>
      </div>

      <div className="dlg-body qr-dlg-body">
        <div className="qr-mode-bar">
          <div className="tabs" role="tablist" aria-label={tr('Méthode de lecture')}>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'camera'}
              onClick={() => setTab('camera')}
            >
              {tr('Caméra en direct')}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'upload'}
              onClick={() => setTab('upload')}
            >
              {tr('Image de la boucle')}
            </button>
          </div>

          {tab === 'camera' && cameras.length > 1 && (
            <select
              className="field-in qr-cam-select"
              aria-label={tr('Choisir une caméra')}
              value={selectedCameraId}
              onChange={(e) => setSelectedCameraId(e.target.value)}
            >
              {cameras.map((c, i) => (
                <option key={c.deviceId || i} value={c.deviceId}>
                  {c.label || tr('Caméra {n}', { n: i + 1 })}
                </option>
              ))}
            </select>
          )}
        </div>

        {tab === 'camera' ? (
          <div className="qr-viewport">
            <video ref={videoRef} className="qr-video" playsInline muted autoPlay />
            {camStatus === 'active' && (
              <div className="qr-reticle" aria-hidden="true">
                <span className="qr-c tl" />
                <span className="qr-c tr" />
                <span className="qr-c bl" />
                <span className="qr-c br" />
              </div>
            )}
            {camStatus === 'starting' && (
              <div className="qr-overlay-msg">
                <span>{tr('Activation de la caméra…')}</span>
              </div>
            )}
            {camStatus === 'error' && (
              <div className="qr-overlay-msg is-err">
                <p>{camError}</p>
                <div className="qr-overlay-actions">
                  <button type="button" className="btn small primary" onClick={() => setTab('upload')}>
                    {tr('Importer une image')}
                  </button>
                  <button type="button" className="btn small" onClick={() => startCamera(selectedCameraId || undefined)}>
                    {tr('Réessayer la caméra')}
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : (
          <div
            className={`qr-dropzone${dragOver ? ' is-drag' : ''}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer?.files?.[0];
              if (f) processFile(f);
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              hidden
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) processFile(f);
                e.target.value = '';
              }}
            />
            {previewUrl ? (
              <img src={previewUrl} alt="" className="qr-preview-img" />
            ) : (
              <p className="muted" style={{ margin: '0 0 10px' }}>
                {tr('Sélectionnez une photo de la boucle auriculaire, glissez-la ici ou collez une capture (Ctrl+V).')}
              </p>
            )}
            <button type="button" className="btn dark" onClick={() => fileInputRef.current?.click()}>
              {tr('Choisir une image QR')}
            </button>
          </div>
        )}

        <form
          className="qr-manual-form"
          onSubmit={(e) => {
            e.preventDefault();
            handleLookup(manualCode, false);
          }}
        >
          <input
            type="text"
            className="field-in"
            dir="auto"
            value={manualCode}
            onChange={(e) => setManualCode(e.target.value)}
            placeholder={tr('Code QR ou n° de boucle (lecteur USB)…')}
            aria-label={tr('Code QR ou n° de boucle')}
          />
          <button type="submit" className="btn primary" disabled={lookingUp || !manualCode.trim()}>
            {tr('Ouvrir la fiche')}
          </button>
        </form>

        {lookingUp && (
          <div className="qr-status muted">{tr('Recherche de la fiche…')}</div>
        )}

        {notFoundCode && (
          <div className="qr-status is-warn">
            {lastCode === notFoundCode
              ? tr('Aucun animal trouvé pour : « {c} »', { c: notFoundCode })
              : notFoundCode}
          </div>
        )}

        {candidates.length > 0 && (
          <div className="qr-candidates">
            <div className="qr-cand-title">{tr('Plusieurs animaux correspondent — choisissez la fiche :')}</div>
            <div className="tag-row tight">
              {candidates.map((c) => (
                <button
                  key={`${c.kind}-${c.id}`}
                  type="button"
                  className="btn small"
                  onClick={() => {
                    stopStream();
                    onNavigateAnimal(c);
                  }}
                >
                  <strong>{c.number}</strong> · {kindLabel(c.kind)}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

interface TagCardModalProps {
  animal: AnimalSummary;
  onClose: () => void;
}

const TagCardModal: React.FC<TagCardModalProps> = ({ animal, onClose }) => {
  const [qrDataUrl, setQrDataUrl] = useState<string>('');
  const dir = getLang() === 'ar' ? 'rtl' : 'ltr';
  const payload = `GT:${animal.kind}:${animal.number}`;
  const kindLabel = tr(window.GT?.KIND?.[animal.kind] || animal.kind);

  useEffect(() => {
    QRCode.toDataURL(payload, {
      width: 240,
      margin: 2,
      color: { dark: '#123026', light: '#ffffff' },
      errorCorrectionLevel: 'M',
    })
      .then(setQrDataUrl)
      .catch(() => setQrDataUrl(''));
  }, [payload]);

  const buildStickerPng = async (): Promise<string> => {
    const canvas = document.createElement('canvas');
    canvas.width = 420;
    canvas.height = 500;
    const ctx = canvas.getContext('2d');
    if (!ctx || !qrDataUrl) return '';
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = '#123026';
    ctx.lineWidth = 4;
    ctx.strokeRect(12, 12, 396, 476);

    ctx.fillStyle = '#f2c316';
    ctx.fillRect(14, 14, 392, 102);
    ctx.fillStyle = '#121c16';
    ctx.font = 'bold 18px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText(kindLabel, 210, 48);
    ctx.font = 'bold 42px sans-serif';
    ctx.fillText(String(animal.number), 210, 96);

    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = reject;
      el.src = qrDataUrl;
    });
    ctx.drawImage(img, 90, 142, 240, 240);

    ctx.fillStyle = '#3d4f44';
    ctx.font = '600 18px monospace';
    ctx.fillText(payload, 210, 422);
    ctx.font = '500 14px sans-serif';
    ctx.fillText(tr('Animals farm'), 210, 456);
    return canvas.toDataURL('image/png');
  };

  const handleDownload = async () => {
    const dataUrl = await buildStickerPng();
    if (!dataUrl) return;
    const fileName = `qr-boucle-${animal.number}.png`;
    if (window.Bridge?.hasHost?.() && window.GT?.saveFile) {
      const b64 = dataUrl.split(',')[1] || '';
      await window.GT.saveFile(fileName, 'image/png', b64);
      return;
    }
    const a = document.createElement('a');
    a.href = dataUrl;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const handlePrint = () => {
    if (!window.GT?.printDoc || !qrDataUrl) return;
    const esc = window.GT.esc;
    const body = `<div style="display:flex;justify-content:center;padding:24px">
      <div style="border:2px solid #123026;border-radius:12px;width:300px;overflow:hidden;text-align:center;background:#fff">
        <div style="background:#f2c316;color:#121c16;padding:14px 16px">
          <div style="font-size:13px;font-weight:700">${esc(kindLabel)}</div>
          <div style="font-size:32px;font-weight:800;line-height:1.15">${esc(animal.number)}</div>
        </div>
        <div style="padding:18px 18px 8px">
          <img src="${qrDataUrl}" alt="${esc(payload)}" style="width:210px;height:210px;display:block;margin:0 auto">
        </div>
        <div style="padding:0 16px 16px;font-family:monospace;font-size:13px;color:#3d4f44">${esc(payload)}</div>
      </div>
    </div>`;
    window.GT.printDoc(tr('Boucle QR — {n}', { n: animal.number }), kindLabel, body, false);
  };

  return (
    <div className="qr-modal" dir={dir}>
      <div className="dlg-head">
        <h2>{tr('QR code de la boucle')}</h2>
        <button type="button" className="btn small ghost" onClick={onClose}>
          {tr('Fermer')}
        </button>
      </div>
      <div className="dlg-body qr-card-body">
        <div className="qr-tag-card">
          <div className="qr-tag-top">
            <span>{kindLabel}</span>
            <strong className="num">{animal.number}</strong>
          </div>
          <div className="qr-tag-img-wrap">
            {qrDataUrl && <img src={qrDataUrl} alt={payload} className="qr-tag-img" />}
          </div>
          <div className="qr-tag-code">{payload}</div>
        </div>
        <p className="muted" style={{ margin: 0, textAlign: 'center', fontSize: '13.5px' }}>
          {tr('Scannez ce QR code avec le lecteur QR pour ouvrir directement la fiche de cet animal.')}
        </p>
      </div>
      <div className="dlg-foot">
        <button type="button" className="btn" onClick={handleDownload}>
          {tr('Télécharger PNG')}
        </button>
        <button type="button" className="btn primary" onClick={handlePrint}>
          {tr('Imprimer')}
        </button>
      </div>
    </div>
  );
};

let activeDlgRoot: Root | null = null;

function openInDialog(renderContent: (close: () => void) => React.ReactElement, wide = false): void {
  const dlg = document.getElementById('dlg') as HTMLDialogElement | null;
  if (!dlg) return;
  if (activeDlgRoot) {
    try {
      activeDlgRoot.unmount();
    } catch {
      /* ignore */
    }
    activeDlgRoot = null;
  }
  if (dlg.open) dlg.close();
  dlg.innerHTML = '';
  dlg.classList.toggle('wide', wide);

  const host = document.createElement('div');
  dlg.appendChild(host);
  const root = createRoot(host);
  activeDlgRoot = root;

  const cleanup = () => {
    if (activeDlgRoot === root) {
      try {
        root.unmount();
      } catch {
        /* ignore */
      }
      activeDlgRoot = null;
    }
  };
  dlg.onclose = cleanup;

  const close = () => {
    if (dlg.open) dlg.close();
    else cleanup();
  };

  root.render(renderContent(close));
  dlg.showModal();
}

export function openScanner(): void {
  openInDialog(
    (close) => (
      <ScannerModal
        onClose={close}
        onNavigateAnimal={(animal) => {
          close();
          window.location.hash = `#/animal/${animal.kind}/${animal.id}`;
        }}
      />
    ),
    false,
  );
}

export function openTagCard(animal: AnimalSummary): void {
  openInDialog((close) => <TagCardModal animal={animal} onClose={close} />, false);
}

if (typeof window !== 'undefined') {
  window.EarTagQR = { openScanner, openTagCard, decodeImageFile };
}
