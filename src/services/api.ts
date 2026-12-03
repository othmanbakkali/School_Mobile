import { Capacitor } from '@capacitor/core';

export const REMOTE_API_BASE_URL = 'https://scolarite.alibdaealamia.ma';

export function isNativeApp(): boolean {
  if (typeof window === 'undefined') return false;

  try {
    if (Capacitor.isNativePlatform()) return true;
    const platform = Capacitor.getPlatform();
    if (platform === 'android' || platform === 'ios') return true;
  } catch (e) {
    // Ignore error in environments where Capacitor is not initialized
  }

  const win = window as any;
  if (win.androidBridge || win._cordovaNative || win.webkit?.messageHandlers?.bridge) {
    return true;
  }

  if (win.location) {
    const origin = win.location.origin || '';
    const href = win.location.href || '';
    if (origin.startsWith('capacitor://') || origin.startsWith('ionic://') || href.startsWith('file://')) {
      return true;
    }
    // Capacitor Android loads from http://localhost or https://localhost with NO dev port
    if ((origin === 'http://localhost' || origin === 'https://localhost') && (!win.location.port || win.location.port === '80' || win.location.port === '443')) {
      return true;
    }
  }

  return false;
}

export function setApiBaseUrl(url: string) {
  if (!isNativeApp()) {
    localStorage.removeItem('api_base_url');
    return;
  }

  if (!url) return;

  let baseUrl = url.trim();
  try {
    const parsed = new URL(baseUrl);
    if (parsed.port === '8069') {
      parsed.port = '3000';
      baseUrl = parsed.origin;
    } else if (parsed.hostname.includes('adminschool') || parsed.hostname.startsWith('admin.')) {
      baseUrl = REMOTE_API_BASE_URL;
    }
  } catch (e) {
    // Keep original
  }
  // Remove trailing slash for consistency
  baseUrl = baseUrl.replace(/\/+$/, '');

  // Safety guard: adminschool is Odoo backend, NOT the Node.js API server!
  if (baseUrl.includes('adminschool') || baseUrl.includes('admin.alibdaealamia.ma')) {
    baseUrl = REMOTE_API_BASE_URL;
  }

  localStorage.setItem('api_base_url', baseUrl);
}

export function getApiBaseUrl(): string {
  // 1. Native Mobile App (Capacitor / Android APK / iOS)
  // Inside the APK, there is NO local API server, so requests MUST go to the remote backend!
  if (isNativeApp()) {
    const saved = localStorage.getItem('api_base_url');
    if (saved && !saved.includes('adminschool') && !saved.includes('admin.') && saved.startsWith('http')) {
      return saved.replace(/\/+$/, '');
    }
    const envApiUrl = import.meta.env.VITE_API_URL;
    if (envApiUrl && envApiUrl.startsWith('http')) {
      return envApiUrl.replace(/\/+$/, '');
    }
    return REMOTE_API_BASE_URL;
  }

  // 2. Web browser in local development
  if (import.meta.env.DEV) {
    return '';
  }

  // 3. Web browser in production on scolarite.alibdaealamia.ma
  return '';
}

export async function apiRequest(path: string, body: any) {
  let baseUrl = getApiBaseUrl();
  let url = path.startsWith('http') ? path : `${baseUrl}${path}`;

  // Extra safety guarantee: In native app, NEVER allow a relative URL
  if (isNativeApp() && !url.startsWith('http')) {
    url = `${REMOTE_API_BASE_URL}${url.startsWith('/') ? '' : '/'}${url}`;
  }

  console.log(`[API Request] Calling ${url}`);

  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: { 
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify(body),
    });

    const contentType = response.headers.get("content-type") || "";
    const text = await response.text();

    if (!response.ok) {
      let errorMsg = text;
      try {
        const json = JSON.parse(text);
        if (json.message) errorMsg = json.message;
      } catch (e) {
        // Not JSON, keep text
      }
      throw new Error(`Erreur Serveur (${response.status}): ${errorMsg || 'Pas de réponse'}`);
    }

    try {
      return JSON.parse(text);
    } catch (e) {
      console.error(`Request to ${url} failed to parse JSON. Content-Type: ${contentType}. Body:`, text.slice(0, 300));
      if (text.includes('<!DOCTYPE') || text.includes('<html')) {
        throw new Error(`Le serveur (${url}) a renvoyé une page Web au lieu de données JSON. Vérifiez l'adresse de connexion.`);
      }
      throw new Error(`Le serveur (${url}) n'a pas renvoyé de JSON valide`);
    }
  } catch (error: any) {
    console.error(`Request to ${url} failed:`, error);
    if (error.message === 'Failed to fetch' || error.name === 'TypeError') {
      throw new Error(`Impossible de contacter le serveur (${url}). Vérifiez votre connexion Internet.`);
    }
    throw error;
  }
}
