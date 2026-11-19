# Фронт на реальном бэке (2 строки вместо «прокси пока не настроен»)

`frontend-ng/proxy.conf.json`:
{
  "/api/v1/auth":     { "target": "http://localhost:8002", "secure": false },
  "/api/v1/kyc":      { "target": "http://localhost:8002", "secure": false },
  "/api/v1/users":    { "target": "http://localhost:8002", "secure": false },
  "/api/v1/audit":    { "target": "http://localhost:8002", "secure": false },
  "/api/v1":          { "target": "http://localhost:8001", "secure": false }
}
В `angular.json` у serve: "options": { "proxyConfig": "proxy.conf.json" }.
В `src/main.ts`: const USE_MOCKS = localStorage.getItem('mocks') !== '0';  (выключить: localStorage.setItem('mocks','0'))
