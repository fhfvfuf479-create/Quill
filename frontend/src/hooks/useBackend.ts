import { useEffect, useState } from 'react';

declare global {
  interface Window {
    backend?: any;
    qt?: any;
    QWebChannel?: any;
  }
}

let cachedBackend: any = null;
let channelCreated = false;
let initPromise: Promise<any> | null = null;

function loadQWebChannelScript(): Promise<void> {
  if (window.QWebChannel) return Promise.resolve();
  return new Promise((resolve) => {
    const script = document.createElement('script');
    script.src = './qwebchannel.js';
    script.onload = () => resolve();
    script.onerror = () => resolve();
    document.head.appendChild(script);
  });
}

function waitForBackend(): Promise<any> {
  if (cachedBackend) return Promise.resolve(cachedBackend);
  if (initPromise) return initPromise;

  initPromise = new Promise((resolve, reject) => {
    let attempts = 0;
    const maxAttempts = 100;

    async function tryConnect() {
      attempts++;

      if (cachedBackend) {
        resolve(cachedBackend);
        return;
      }

      // Ensure QWebChannel is loaded
      if (!window.QWebChannel) {
        await loadQWebChannelScript();
      }

      // Case 1: backend was pre-set by Python
      if (window.backend) {
        cachedBackend = window.backend;
        resolve(cachedBackend);
        return;
      }

      // Case 2: Create QWebChannel (only once!)
      if (!channelCreated && window.QWebChannel && window.qt?.webChannelTransport) {
        channelCreated = true;
        try {
          new window.QWebChannel(window.qt.webChannelTransport, (channel: any) => {
            if (channel && channel.objects && channel.objects.backend) {
              cachedBackend = channel.objects.backend;
              window.backend = cachedBackend;
              resolve(cachedBackend);
            } else {
              channelCreated = false;
              setTimeout(tryConnect, 200);
            }
          });
          return;
        } catch (e) {
          channelCreated = false;
        }
      }

      if (attempts >= maxAttempts) {
        initPromise = null;
        reject(new Error('Backend timeout'));
        return;
      }
      setTimeout(tryConnect, 100);
    }

    tryConnect();
  });

  return initPromise;
}

export function call<T = any>(method: string, ...args: any[]): Promise<T> {
  return waitForBackend().then((backend) => {
    const result = backend[method](...args)
    // Backend always returns JSON strings — auto-parse
    if (result && typeof result.then === 'function') {
      return result.then((r: any) => {
        if (typeof r === 'string') {
          try { return JSON.parse(r) } catch { return r }
        }
        return r
      })
    }
    if (typeof result === 'string') {
      try { return JSON.parse(result) } catch { return result }
    }
    return result
  })
}

export function callVoid(method: string, ...args: any[]): Promise<void> {
  console.log(`[callVoid] calling: ${method}`, args)
  return waitForBackend().then((backend) => {
    console.log(`[callVoid] backend resolved, calling ${method}`)
    if (!backend || typeof backend[method] !== 'function') {
      console.error(`[callVoid] backend.${method} is not a function!`, typeof backend[method])
      return
    }
    const result = backend[method](...args);
    if (result && typeof result.then === 'function') {
      return result.then(() => {
        console.log(`[callVoid] ${method} completed`)
      }).catch((err: any) => {
        console.error(`[callVoid] ${method} rejected:`, err)
      });
    }
    console.log(`[callVoid] ${method} returned sync`)
  }).catch((err: any) => {
    console.error(`[callVoid] waitForBackend failed for ${method}:`, err)
  });
}

export function onSignal(signal: string, callback: (...args: any[]) => void): () => void {
  let disconnected = false;
  waitForBackend().then((backend) => {
    if (disconnected || !backend || !backend[signal]) return;
    try { backend[signal].connect(callback); } catch (_) {}
  });
  return () => { disconnected = true; };
}

export function useBackendReady(): boolean {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    waitForBackend().then(() => setReady(true)).catch(() => {});
  }, []);
  return ready;
}
