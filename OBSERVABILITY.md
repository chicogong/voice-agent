# Voice Agent - Observability Stack

完整的可观测性解决方案，包含分布式追踪、日志聚合和可视化监控。

## 概述

本项目实现了三大核心可观测性组件：

1. **OpenTelemetry 分布式追踪** - 跟踪请求在系统中的完整路径
2. **ELK Stack 日志聚合** - 集中式日志收集、存储和分析
3. **Grafana 仪表板** - 实时监控和可视化

## 架构

```
┌─────────────────────────────────────────────────────────────┐
│                      Voice Agent Application                 │
│  ┌────────────┐  ┌────────────┐  ┌────────────────────────┐│
│  │  Tracing   │  │  Logging   │  │  Metrics               ││
│  │ (OpenTel)  │  │   (JSON)   │  │ (Prometheus)           ││
│  └──────┬─────┘  └─────┬──────┘  └───────┬────────────────┘│
└─────────┼──────────────┼─────────────────┼─────────────────┘
          │              │                 │
          ▼              ▼                 ▼
    ┌─────────┐    ┌──────────┐     ┌────────────┐
    │  Tempo  │    │   Loki   │     │ Prometheus │
    │ Jaeger  │    │Promtail  │     │            │
    └────┬────┘    └─────┬────┘     └──────┬─────┘
         │               │                  │
         │        ┌──────┴──────┐          │
         │        │             │          │
         │   ┌────▼────┐  ┌─────▼─────┐   │
         │   │  ELK    │  │           │   │
         │   │ Stack   │  │           │   │
         │   └─────────┘  │           │   │
         │                │           │   │
         └────────────────┼───────────┼───┘
                          ▼           ▼
                    ┌─────────────────────┐
                    │      Grafana        │
                    │   (Visualization)   │
                    └─────────────────────┘
```

## 快速开始

### 1. 启动完整的可观测性栈

```bash
# 启动所有服务（应用 + 可观测性工具）
docker-compose -f docker-compose.observability.yml up -d

# 查看服务状态
docker-compose -f docker-compose.observability.yml ps

# 查看日志
docker-compose -f docker-compose.observability.yml logs -f voice-agent
```

### 2. 访问各个服务

| 服务 | URL | 默认凭据 | 用途 |
|------|-----|---------|------|
| Voice Agent API | http://localhost:8000 | - | 主应用程序 |
| Grafana | http://localhost:3000 | admin/admin | 统一可视化平台 |
| Prometheus | http://localhost:9090 | - | 指标查询和告警 |
| Jaeger UI | http://localhost:16686 | - | 追踪可视化 |
| Kibana | http://localhost:5601 | - | 日志分析 |
| Loki | http://localhost:3100 | - | 日志聚合 |

### 3. 启用追踪功能

在 `.env` 文件中添加：

```bash
# 启用 OpenTelemetry 分布式追踪
TRACING_ENABLED=true
OTLP_ENDPOINT=http://tempo:4317
ENVIRONMENT=production

# 日志格式设置为 JSON（用于 ELK）
LOG_FORMAT=json
LOG_LEVEL=INFO
```

## 组件详解

### 1. OpenTelemetry 分布式追踪

#### 功能特性

- **自动埋点**：FastAPI、HTTPX、Redis 自动追踪
- **手动埋点**：使用 `@trace_function` 装饰器
- **追踪上下文传播**：完整的请求链路追踪
- **性能分析**：P50、P95、P99 延迟统计

#### 使用示例

```python
from backend.tracing import trace_function

@trace_function(name="custom_operation")
async def my_function(param: str):
    # 此函数调用会自动生成 span
    result = await some_operation(param)
    return result
```

#### 配置选项

```python
# backend/config.py
tracing_enabled: bool = True
otlp_endpoint: str = "http://localhost:4317"
trace_sample_rate: float = 0.1  # 采样率 10%
service_name: str = "voice-agent"
environment: str = "production"
```

#### 查看追踪数据

1. **Jaeger UI**: http://localhost:16686
   - 搜索服务：`voice-agent`
   - 查看追踪详情和依赖关系图

2. **Grafana (Tempo数据源)**
   - 使用 Explore 功能
   - 通过 TraceID 查询特定追踪

### 2. 结构化日志 (ELK Stack)

#### 日志格式

所有日志采用 JSON 格式，包含以下字段：

```json
{
  "timestamp": "2024-01-03T10:30:45.123456Z",
  "level": "INFO",
  "logger": "backend.main",
  "message": "Request processed successfully",
  "service": "voice-agent",
  "version": "2.1.0",
  "environment": "production",
  "trace_id": "a1b2c3d4e5f6...",
  "span_id": "1234567890ab...",
  "request_id": "req-uuid-1234",
  "http_method": "POST",
  "http_path": "/chat",
  "http_status": 200,
  "duration_ms": 123.45
}
```

#### 使用结构化日志

```python
from backend.logging_config import get_logger

logger = get_logger(__name__)

# 基础日志
logger.info("Processing request", user_id="user123", session_id="session456")

# HTTP 请求日志
logger.log_request(
    method="POST",
    path="/chat",
    status_code=200,
    duration=0.123,
    user_id="user123"
)

# LLM 请求日志
logger.log_llm_request(
    model="claude-3-5-sonnet",
    tokens=1500,
    duration=2.5,
    session_id="session456"
)

# 错误日志
try:
    risky_operation()
except Exception as e:
    logger.log_error(e, context="additional_info")
```

#### 日志查询 (Kibana)

1. 访问 http://localhost:5601
2. 创建索引模式：`voice-agent-logs-*`
3. 使用 KQL 查询语法：

```
# 查找所有错误
level: "ERROR"

# 查找特定用户的请求
user_id: "user123" AND http_method: "POST"

# 查找慢请求（>1秒）
duration_ms > 1000

# 追踪特定请求链路
trace_id: "a1b2c3d4e5f6..."
```

#### 日志查询 (Loki + Grafana)

1. 在 Grafana 中选择 Loki 数据源
2. 使用 LogQL 查询语法：

```logql
# 查找所有错误日志
{service="voice-agent"} |= "ERROR"

# 查找特定 trace
{service="voice-agent"} | json | trace_id="a1b2c3d4..."

# 统计每分钟错误数
rate({service="voice-agent"} |= "ERROR" [1m])
```

### 3. Grafana 仪表板

#### 预配置的仪表板

已创建 `Voice Agent - Overview` 仪表板，包含：

1. **请求指标**
   - 请求速率 (QPS)
   - P95 延迟
   - 错误率

2. **会话指标**
   - 活跃会话数
   - WebSocket 连接数

3. **TTS 缓存**
   - 缓存命中率
   - 缓存大小

4. **LLM 指标**
   - 请求延迟分布
   - Token 使用量
   - 按模型的请求数

5. **HTTP 状态分布**
   - 饼图显示 2xx/4xx/5xx

#### 自定义仪表板

Grafana 支持三种数据源：

**Prometheus（指标）**
```promql
# 平均响应时间
rate(voice_agent_http_request_duration_seconds_sum[5m])
/
rate(voice_agent_http_request_duration_seconds_count[5m])

# 错误率
rate(voice_agent_errors_total[5m])

# LLM Token 使用
sum(rate(voice_agent_llm_tokens_total[5m])) by (model)
```

**Loki（日志）**
```logql
# 日志量趋势
sum(rate({service="voice-agent"}[1m]))

# 错误日志计数
sum by (level) (count_over_time({service="voice-agent"} |= "ERROR" [5m]))
```

**Tempo/Jaeger（追踪）**
- 通过 TraceID 关联日志和追踪
- 可视化服务依赖关系

### 4. Prometheus 指标

#### 已实现的指标

```python
# HTTP 请求
voice_agent_http_requests_total
voice_agent_http_request_duration_seconds

# 会话管理
voice_agent_active_sessions
voice_agent_websocket_connections

# TTS 缓存
voice_agent_tts_cache_hits_total
voice_agent_tts_cache_misses_total

# LLM 请求
voice_agent_llm_request_duration_seconds
voice_agent_llm_tokens_total

# 错误
voice_agent_errors_total
```

#### 查询示例

访问 http://localhost:9090 并使用以下查询：

```promql
# 每秒请求数
rate(voice_agent_http_requests_total[5m])

# P95 延迟
histogram_quantile(0.95,
  rate(voice_agent_http_request_duration_seconds_bucket[5m])
)

# 缓存命中率
rate(voice_agent_tts_cache_hits_total[5m])
/
(rate(voice_agent_tts_cache_hits_total[5m]) + rate(voice_agent_tts_cache_misses_total[5m]))
```

## 配置文件说明

### Prometheus (`observability/prometheus/prometheus.yml`)

- 抓取间隔：15秒
- 数据保留：30天
- 抓取目标：voice-agent, redis, grafana, loki, tempo

### Loki (`observability/loki/loki-config.yml`)

- 存储：本地文件系统
- 日志保留：31天
- 索引周期：24小时
- 压缩：启用

### Promtail (`observability/promtail/promtail-config.yml`)

- 日志来源：Docker 容器日志
- 标签提取：service, level, trace_id, span_id
- 指标生成：日志行数、HTTP 请求延迟

### Tempo (`observability/tempo/tempo.yml`)

- 接收器：OTLP (gRPC & HTTP), Jaeger
- 追踪保留：7天
- 指标生成：服务图、Span 指标
- 远程写入：Prometheus

## 最佳实践

### 1. 追踪采样

生产环境建议使用采样以降低开销：

```bash
# .env
TRACE_SAMPLE_RATE=0.1  # 采样 10% 的请求
```

对于关键路径，可以使用强制采样：

```python
from opentelemetry import trace

# 强制采样某个 span
span = trace.get_current_span()
span.set_attribute("sampling.priority", 1)
```

### 2. 日志级别

根据环境设置合适的日志级别：

```bash
# 开发环境
LOG_LEVEL=DEBUG
LOG_FORMAT=text

# 生产环境
LOG_LEVEL=INFO
LOG_FORMAT=json
```

### 3. 关联追踪和日志

所有日志自动包含 `trace_id` 和 `span_id`，可以在 Grafana 中实现：

1. 在 Loki 查询中点击日志行
2. 选择 "Show trace"
3. 自动跳转到 Tempo/Jaeger 查看完整追踪

### 4. 告警配置

在 Prometheus 中配置告警规则：

```yaml
groups:
  - name: voice_agent_alerts
    rules:
      - alert: HighErrorRate
        expr: rate(voice_agent_errors_total[5m]) > 0.05
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High error rate detected"

      - alert: HighLatency
        expr: histogram_quantile(0.95, rate(voice_agent_http_request_duration_seconds_bucket[5m])) > 2
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High P95 latency detected"
```

### 5. 仪表板导出

导出 Grafana 仪表板以供版本控制：

```bash
# 导出仪表板
curl -u admin:admin http://localhost:3000/api/dashboards/uid/<dashboard-uid> \
  | jq '.dashboard' > grafana/dashboards/my-dashboard.json
```

## 故障排查

### 追踪未显示

1. 检查 `TRACING_ENABLED=true`
2. 验证 Tempo 服务运行：`docker-compose ps tempo`
3. 查看应用日志：`docker-compose logs voice-agent | grep -i trace`

### 日志未出现在 Loki

1. 确保 `LOG_FORMAT=json`
2. 检查 Promtail 连接：`docker-compose logs promtail`
3. 验证 Docker 标签：`docker inspect voice-agent | grep logging=promtail`

### Grafana 无法连接数据源

1. 检查数据源配置：Grafana → Configuration → Data Sources
2. 验证网络连接：从 Grafana 容器内 `ping prometheus`
3. 查看 Grafana 日志：`docker-compose logs grafana`

### 指标缺失

1. 访问 `/metrics` 端点验证指标暴露
2. 检查 Prometheus targets：http://localhost:9090/targets
3. 验证 Prometheus 配置文件

## 性能影响

| 组件 | CPU 开销 | 内存开销 | 网络开销 |
|------|---------|---------|---------|
| OpenTelemetry (10%采样) | ~1-2% | ~50MB | ~10KB/req |
| 结构化日志 | ~0.5% | ~20MB | ~1KB/log |
| Prometheus 指标 | ~0.5% | ~30MB | ~0.1KB/req |
| **总计** | **~2-3%** | **~100MB** | **~11KB/req** |

## 扩展建议

### 水平扩展

在 docker-compose 中增加副本：

```yaml
voice-agent:
  deploy:
    replicas: 3
```

Prometheus 会自动发现所有实例。

### 长期存储

配置 Prometheus 远程写入到时序数据库：

```yaml
# prometheus.yml
remote_write:
  - url: "http://victoriametrics:8428/api/v1/write"
```

### 分布式追踪后端

生产环境可使用专业追踪后端：

- Jaeger (Cassandra/Elasticsearch)
- Zipkin
- AWS X-Ray
- Google Cloud Trace

## 参考资料

- [OpenTelemetry 文档](https://opentelemetry.io/docs/)
- [Grafana Loki 文档](https://grafana.com/docs/loki/latest/)
- [Prometheus 文档](https://prometheus.io/docs/)
- [ELK Stack 文档](https://www.elastic.co/guide/index.html)
- [Grafana 文档](https://grafana.com/docs/grafana/latest/)

## 支持

如有问题，请查看：

1. 应用日志：`docker-compose logs voice-agent`
2. 健康检查：http://localhost:8000/health
3. Prometheus targets：http://localhost:9090/targets
4. Grafana 数据源：http://localhost:3000/datasources
