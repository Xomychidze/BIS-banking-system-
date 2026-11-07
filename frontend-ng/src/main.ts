import { isDevMode } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';

const USE_MOCKS = true; // поставь true, чтобы включить моки обратно

async function enableMocking() {
  if (!USE_MOCKS || !isDevMode()) return;
  const { worker } = await import('./mocks/browser');
  await worker.start({ onUnhandledRequest: 'bypass' });
}

enableMocking().then(() =>
  bootstrapApplication(App, appConfig).catch(err => console.error(err)),
);