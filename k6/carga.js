import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:30080';
const BILLETERAS = ['cliente-001', 'cliente-002', 'comercio-001'];
const JSON_HEADERS = { 'Content-Type': 'application/json' };

export const options = {
  stages: [
    { duration: '30s', target: 20 },
    { duration: '1m', target: 20 },
    { duration: '30s', target: 100 },
    { duration: '2m', target: 100 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_failed: ['rate<0.005'],
    http_req_duration: ['p(95)<500'],
    checks: ['rate>0.99'],
  },
};

function azar(lista) {
  return lista[Math.floor(Math.random() * lista.length)];
}

function consultarSaldo() {
  const id = azar(BILLETERAS);
  const res = http.get(`${BASE_URL}/wallets/${id}`, { tags: { name: 'GET /wallets/{id}' } });
  check(res, { 'saldo 200': (r) => r.status === 200 });
}

function pagar() {
  const [origen, destino] = Math.random() < 0.5
    ? ['cliente-001', 'cliente-002']
    : ['cliente-002', 'cliente-001'];
  const res = http.post(
    `${BASE_URL}/payments`,
    JSON.stringify({ origen, destino, monto: 100 }),
    { headers: JSON_HEADERS, tags: { name: 'POST /payments' } },
  );
  check(res, { 'pago 200': (r) => r.status === 200 });
}

function billeteraInexistente() {
  const res = http.get(`${BASE_URL}/wallets/no-existe`, {
    tags: { name: 'GET /wallets/{id}' },
    responseCallback: http.expectedStatuses(404),
  });
  check(res, { 'inexistente 404': (r) => r.status === 404 });
}

function pagoInvalido() {
  const res = http.post(
    `${BASE_URL}/payments`,
    JSON.stringify({ origen: 'cliente-001', destino: 'cliente-002', monto: 0 }),
    { headers: JSON_HEADERS, tags: { name: 'POST /payments' }, responseCallback: http.expectedStatuses(400) },
  );
  check(res, { 'monto invalido 400': (r) => r.status === 400 });
}

export default function () {
  const p = Math.random();
  if (p < 0.6) consultarSaldo();
  else if (p < 0.85) pagar();
  else if (p < 0.95) billeteraInexistente();
  else pagoInvalido();
  sleep(0.5 + Math.random());
}
