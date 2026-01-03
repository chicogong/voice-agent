# Load Testing Guide

负载测试工具和指南，用于测试 Voice Agent 应用的性能和可靠性。

## 测试工具

### 1. Locust (Python)

**安装**:
```bash
pip install locust
```

**运行**:
```bash
# 启动 Web UI (推荐)
locust -f tests/load/locustfile.py --host=http://localhost:8000

# 访问: http://localhost:8089
# 配置用户数和 spawn rate，点击 Start

# 无头模式 (headless)
locust -f tests/load/locustfile.py \
  --host=http://localhost:8000 \
  --users 100 \
  --spawn-rate 10 \
  --run-time 5m \
  --headless

# 生成 HTML 报告
locust -f tests/load/locustfile.py \
  --host=http://localhost:8000 \
  --users 100 \
  --spawn-rate 10 \
  --run-time 5m \
  --headless \
  --html tests/load/locust-report.html
```

**User Classes**:
- `VoiceAgentUser`: 正常用户行为 (1-3秒间隔)
- `StressTestUser`: 压力测试用户 (0.1-0.5秒间隔)
- `SpikeTestUser`: 突发测试用户 (0-0.1秒间隔)

选择 User Class:
```bash
locust -f tests/load/locustfile.py --host=http://localhost:8000 StressTestUser
```

### 2. K6 (JavaScript)

**安装**:
```bash
# macOS
brew install k6

# Linux
sudo apt-key adv --keyserver hkp://keyserver.ubuntu.com:80 --recv-keys C5AD17C747E3415A3642D57D77C6C491D6AC1D69
echo "deb https://dl.k6.io/deb stable main" | sudo tee /etc/apt/sources.list.d/k6.list
sudo apt-get update
sudo apt-get install k6

# Docker
docker run --rm -i grafana/k6 run - <tests/load/k6-load-test.js
```

**运行**:
```bash
# 默认场景 (5分钟渐进式负载)
k6 run tests/load/k6-load-test.js

# 自定义参数
k6 run --vus 50 --duration 2m tests/load/k6-load-test.js

# 多阶段测试
k6 run --stage "1m:10,2m:50,1m:100,1m:0" tests/load/k6-load-test.js

# 指定目标 URL
BASE_URL=http://production-server:8000 k6 run tests/load/k6-load-test.js

# 生成 JSON 报告
k6 run --out json=tests/load/k6-results.json tests/load/k6-load-test.js
```

### 3. 简单 Python 脚本

**运行**:
```bash
python tests/load/simple_load_test.py --users 10 --duration 60
```

## 测试场景

### Smoke Test (冒烟测试)
验证基本功能，最小负载：
```bash
# Locust
locust -f tests/load/locustfile.py --host=http://localhost:8000 --users 1 --spawn-rate 1 --run-time 1m --headless

# K6
k6 run --vus 1 --duration 1m tests/load/k6-load-test.js
```

### Load Test (负载测试)
测试预期负载下的性能：
```bash
# Locust: 50 用户，5分钟
locust -f tests/load/locustfile.py --host=http://localhost:8000 --users 50 --spawn-rate 5 --run-time 5m --headless

# K6: 默认场景
k6 run tests/load/k6-load-test.js
```

### Stress Test (压力测试)
找到系统极限：
```bash
# Locust: 200 用户
locust -f tests/load/locustfile.py --host=http://localhost:8000 StressTestUser --users 200 --spawn-rate 20 --run-time 10m --headless

# K6: 持续增加负载
k6 run --stage "2m:50,2m:100,2m:200,2m:300,2m:0" tests/load/k6-load-test.js
```

### Spike Test (突发测试)
测试突然流量激增：
```bash
# Locust
locust -f tests/load/locustfile.py --host=http://localhost:8000 SpikeTestUser --users 500 --spawn-rate 100 --run-time 2m --headless

# K6
k6 run --stage "30s:10,10s:500,30s:10,10s:0" tests/load/k6-load-test.js
```

### Soak Test (浸泡测试)
长时间运行，检测内存泄漏：
```bash
# Locust: 50 用户，2小时
locust -f tests/load/locustfile.py --host=http://localhost:8000 --users 50 --spawn-rate 5 --run-time 2h --headless

# K6: 1小时
k6 run --vus 50 --duration 1h tests/load/k6-load-test.js
```

## 监控

在负载测试期间，监控以下指标：

### Prometheus Metrics
```bash
# 访问 Prometheus
http://localhost:9090

# 关键查询:
# - 请求率: rate(voice_agent_http_requests_total[1m])
# - 错误率: rate(voice_agent_errors_total[1m])
# - 响应时间: histogram_quantile(0.95, rate(voice_agent_http_request_duration_seconds_bucket[5m]))
# - LLM 延迟: histogram_quantile(0.95, rate(voice_agent_llm_request_duration_seconds_bucket[5m]))
```

### Grafana Dashboard
```bash
# 访问 Grafana
http://localhost:3000

# 查看 Voice Agent Overview 仪表板
```

### Docker Stats
```bash
# 实时监控容器资源
docker stats voice-agent

# 持续监控
watch -n 1 'docker stats --no-stream voice-agent'
```

### Application Logs
```bash
# 实时日志
docker-compose logs -f voice-agent

# 错误日志
docker-compose logs voice-agent | grep -i error

# 慢请求
docker-compose logs voice-agent | grep "duration_ms" | awk '$NF > 1000'
```

## 性能目标

### SLO (Service Level Objectives)

| 指标 | 目标 |
|------|------|
| 可用性 | 99.9% |
| P95 响应时间 | < 2s |
| P99 响应时间 | < 5s |
| 错误率 | < 0.5% |
| 吞吐量 | > 100 req/s |

### 资源限制

| 资源 | 限制 |
|------|------|
| CPU | < 80% |
| 内存 | < 2GB |
| 网络 | < 100 Mbps |
| 磁盘 I/O | < 50% |

## 报告分析

### Locust 报告

查看生成的 HTML 报告:
```bash
open tests/load/locust-report.html
```

关键指标:
- **Request Count**: 总请求数
- **Failure Rate**: 失败率
- **RPS**: 每秒请求数
- **Response Time (ms)**: 响应时间分布

### K6 报告

查看 JSON 报告:
```bash
cat tests/load/k6-summary.json | jq
```

关键指标:
- `http_reqs`: 总请求数
- `http_req_failed`: 失败率
- `http_req_duration`: 响应时间
- `http_req_waiting`: 等待时间

### 生成 Grafana 仪表板

K6 可以将数据发送到 InfluxDB/Prometheus:
```bash
k6 run --out influxdb=http://localhost:8086/k6 tests/load/k6-load-test.js
```

## 故障排查

### 高错误率

1. 检查应用日志
2. 验证依赖服务 (Redis, LLM API)
3. 检查资源使用
4. 查看 Prometheus 告警

### 高延迟

1. 检查 LLM API 延迟
2. 查看数据库查询时间
3. 检查网络延迟
4. 优化代码路径

### 资源耗尽

1. 增加容器资源限制
2. 优化代码性能
3. 实施缓存
4. 水平扩展

## 最佳实践

1. **逐步增加负载**: 不要一次性达到最大负载
2. **监控所有层**: 应用、数据库、网络、系统
3. **记录基线**: 保存正常负载下的性能数据
4. **隔离测试环境**: 不要在生产环境测试
5. **模拟真实流量**: 使用真实的用户行为模式
6. **定期测试**: 每次重大变更后都要测试
7. **分析瓶颈**: 使用 profiling 工具定位性能问题
8. **文档化结果**: 记录测试结果和改进

## CI/CD 集成

在 CI pipeline 中运行负载测试:

```yaml
# .github/workflows/load-test.yml
name: Load Test
on:
  schedule:
    - cron: '0 2 * * 0'  # 每周日 2AM

jobs:
  load-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Setup services
        run: docker-compose up -d
      - name: Wait for ready
        run: sleep 30
      - name: Run K6
        run: |
          docker run --network=host \
            grafana/k6 run - < tests/load/k6-load-test.js
      - name: Upload results
        uses: actions/upload-artifact@v3
        with:
          name: load-test-results
          path: tests/load/k6-summary.json
```

## 相关资源

- [Locust Documentation](https://docs.locust.io/)
- [K6 Documentation](https://k6.io/docs/)
- [Performance Testing Best Practices](https://k6.io/docs/testing-guides/performance-testing/)
- [SRE Book - Load Testing](https://sre.google/sre-book/handling-overload/)
