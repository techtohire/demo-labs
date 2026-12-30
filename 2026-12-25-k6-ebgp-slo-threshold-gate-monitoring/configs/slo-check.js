import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  vus: 4,
  duration: '2s',
  thresholds: {
    http_req_duration: ['p(95)<35'],
    http_req_failed: ['rate<0.01'],
  },
};

export default function () {
  const target = __ENV.TARGET_URL || 'http://172.16.133.20:8080/health';
  const res = http.get(target);
  check(res, { 'status is 200': (r) => r.status === 200 });
  sleep(0.05);
}
