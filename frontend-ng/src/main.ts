import { isDevMode } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';

// Моки включены по умолчанию. Выключить (работать с реальным бэкендом):
//   в консоли браузера: localStorage.setItem('mocks', '0'); location.reload()
//   включить обратно:   localStorage.removeItem('mocks'); location.reload()
// Либо открыть страницу с ?mocks=0 / ?mocks=1
function mocksEnabled(): boolean {
  try {
    const q = new URLSearchParams(location.search).get('mocks');
    if (q === '0' || q === '1') localStorage.setItem('mocks', q);
    // За Caddy/Docker (порт 80/443) всегда настоящий бэкенд: иначе MSW подсовывает фейковый токен, и bank отвечает 401.
    if (q === null && (location.port === '' || location.port === '80' || location.port === '443')) return false;
    return localStorage.getItem('mocks') !== '0';
  } catch {
    return true;
  }
}

async function enableMocking() {
  if (!isDevMode() || !mocksEnabled()) return;
  const { worker } = await import('./mocks/browser');
  await worker.start({ onUnhandledRequest: 'bypass' });
}

enableMocking().then(() =>
  bootstrapApplication(App, appConfig).catch(err => console.error(err)),
);
