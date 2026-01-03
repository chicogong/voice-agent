/**
 * K6 Load Test for Voice Agent API
 *
 * Run with:
 *   k6 run tests/load/k6-load-test.js
 *
 * Run with options:
 *   k6 run --vus 10 --duration 30s tests/load/k6-load-test.js
 *
 * Scenarios:
 *   k6 run --stage "30s:10,1m:50,30s:0" tests/load/k6-load-test.js
 */

import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

// Custom metrics
const healthCheckFailures = new Counter('health_check_failures');
const chatFailures = new Counter('chat_failures');
const ttsFailures = new Counter('tts_failures');
const chatResponseTime = new Trend('chat_response_time');
const ttsResponseTime = new Trend('tts_response_time');
const errorRate = new Rate('error_rate');

// Test configuration
export const options = {
  stages: [
    { duration: '30s', target: 10 },   // Ramp up to 10 users
    { duration: '1m', target: 50 },    // Ramp up to 50 users
    { duration: '2m', target: 50 },    // Stay at 50 users
    { duration: '30s', target: 100 },  // Spike to 100 users
    { duration: '1m', target: 100 },   // Stay at 100 users
    { duration: '30s', target: 0 },    // Ramp down to 0 users
  ],
  thresholds: {
    http_req_duration: ['p(95)<2000'], // 95% of requests should be below 2s
    http_req_failed: ['rate<0.05'],    // Error rate should be below 5%
    error_rate: ['rate<0.05'],         // Custom error rate threshold
    chat_response_time: ['p(95)<3000'], // Chat should respond within 3s
    tts_response_time: ['p(95)<2000'],  // TTS should respond within 2s
  },
};

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';

const testMessages = [
  'Hello, how are you?',
  "What's the weather like today?",
  'Tell me a joke.',
  'What can you help me with?',
  'Explain quantum computing.',
  'Write a short poem.',
  "What's 2+2?",
  'Thank you!',
];

const ttsTexts = [
  'Hello world',
  'This is a test',
  'Good morning',
  'How are you doing?',
];

// Session state
let sessionId = null;

export default function () {
  // 1. Health Check (60% of requests)
  if (Math.random() < 0.6) {
    testHealthCheck();
  }

  // 2. Chat Request (30% of requests)
  if (Math.random() < 0.3) {
    testChatRequest();
  }

  // 3. TTS Request (10% of requests)
  if (Math.random() < 0.1) {
    testTTSRequest();
  }

  // Random sleep between 1-3 seconds
  sleep(Math.random() * 2 + 1);
}

function testHealthCheck() {
  const res = http.get(`${BASE_URL}/health`);

  const checkResult = check(res, {
    'health: status is 200': (r) => r.status === 200,
    'health: status is healthy': (r) => {
      try {
        return r.json().status === 'healthy';
      } catch (e) {
        return false;
      }
    },
  });

  if (!checkResult) {
    healthCheckFailures.add(1);
    errorRate.add(1);
  } else {
    errorRate.add(0);
  }
}

function testChatRequest() {
  const message = testMessages[Math.floor(Math.random() * testMessages.length)];

  const payload = JSON.stringify({
    message: message,
    session_id: sessionId,
  });

  const params = {
    headers: {
      'Content-Type': 'application/json',
    },
    tags: { name: 'ChatRequest' },
  };

  const res = http.post(`${BASE_URL}/chat`, payload, params);

  chatResponseTime.add(res.timings.duration);

  const checkResult = check(res, {
    'chat: status is 200': (r) => r.status === 200,
    'chat: has response': (r) => {
      try {
        const data = r.json();
        if (data.session_id) {
          sessionId = data.session_id;
        }
        return data.response !== undefined;
      } catch (e) {
        return false;
      }
    },
  });

  if (!checkResult) {
    chatFailures.add(1);
    errorRate.add(1);
  } else {
    errorRate.add(0);
  }
}

function testTTSRequest() {
  const text = ttsTexts[Math.floor(Math.random() * ttsTexts.length)];

  const payload = JSON.stringify({
    text: text,
    voice: 'alloy',
    speed: 1.0,
  });

  const params = {
    headers: {
      'Content-Type': 'application/json',
    },
    tags: { name: 'TTSRequest' },
  };

  const res = http.post(`${BASE_URL}/audio/synthesize`, payload, params);

  ttsResponseTime.add(res.timings.duration);

  const checkResult = check(res, {
    'tts: status is 200': (r) => r.status === 200,
    'tts: has audio data': (r) => r.body && r.body.length > 0,
  });

  if (!checkResult) {
    ttsFailures.add(1);
    errorRate.add(1);
  } else {
    errorRate.add(0);
  }
}

// Setup function - runs once at the beginning
export function setup() {
  console.log('🚀 Starting load test...');
  console.log(`📍 Target: ${BASE_URL}`);

  // Verify service is up
  const res = http.get(`${BASE_URL}/health`);
  if (res.status !== 200) {
    throw new Error(`Service is not healthy. Status: ${res.status}`);
  }

  console.log('✅ Service is healthy, starting test...');
}

// Teardown function - runs once at the end
export function teardown(data) {
  console.log('🏁 Load test completed');
}

// Handle summary to generate custom report
export function handleSummary(data) {
  return {
    'tests/load/k6-summary.json': JSON.stringify(data, null, 2),
    stdout: textSummary(data, { indent: ' ', enableColors: true }),
  };
}

function textSummary(data, options) {
  const indent = options.indent || '';
  const colors = options.enableColors || false;

  let summary = '\n';
  summary += '═'.repeat(60) + '\n';
  summary += `${indent}LOAD TEST SUMMARY\n`;
  summary += '═'.repeat(60) + '\n\n';

  // Overall stats
  const metrics = data.metrics;

  summary += `${indent}HTTP Requests:\n`;
  summary += `${indent}  Total: ${metrics.http_reqs.values.count}\n`;
  summary += `${indent}  Failed: ${metrics.http_req_failed.values.passes || 0}\n`;
  summary += `${indent}  Failure Rate: ${(metrics.http_req_failed.values.rate * 100).toFixed(2)}%\n\n`;

  summary += `${indent}Response Time:\n`;
  summary += `${indent}  Average: ${metrics.http_req_duration.values.avg.toFixed(2)}ms\n`;
  summary += `${indent}  Min: ${metrics.http_req_duration.values.min.toFixed(2)}ms\n`;
  summary += `${indent}  Max: ${metrics.http_req_duration.values.max.toFixed(2)}ms\n`;
  summary += `${indent}  P95: ${metrics.http_req_duration.values['p(95)'].toFixed(2)}ms\n`;
  summary += `${indent}  P99: ${metrics.http_req_duration.values['p(99)'].toFixed(2)}ms\n\n`;

  summary += `${indent}Throughput:\n`;
  summary += `${indent}  Requests/sec: ${metrics.http_reqs.values.rate.toFixed(2)}\n`;
  summary += `${indent}  Data Received: ${(metrics.data_received.values.count / 1024 / 1024).toFixed(2)} MB\n`;
  summary += `${indent}  Data Sent: ${(metrics.data_sent.values.count / 1024 / 1024).toFixed(2)} MB\n\n`;

  // Custom metrics
  if (metrics.chat_response_time) {
    summary += `${indent}Chat Performance:\n`;
    summary += `${indent}  Average: ${metrics.chat_response_time.values.avg.toFixed(2)}ms\n`;
    summary += `${indent}  P95: ${metrics.chat_response_time.values['p(95)'].toFixed(2)}ms\n`;
    summary += `${indent}  Failures: ${metrics.chat_failures.values.count || 0}\n\n`;
  }

  if (metrics.tts_response_time) {
    summary += `${indent}TTS Performance:\n`;
    summary += `${indent}  Average: ${metrics.tts_response_time.values.avg.toFixed(2)}ms\n`;
    summary += `${indent}  P95: ${metrics.tts_response_time.values['p(95)'].toFixed(2)}ms\n`;
    summary += `${indent}  Failures: ${metrics.tts_failures.values.count || 0}\n\n`;
  }

  summary += '═'.repeat(60) + '\n';

  return summary;
}
