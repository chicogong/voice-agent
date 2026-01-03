# Voice Agent - Runbook Index

运维手册索引，提供所有关键告警的诊断和处理步骤。

## 概述

本目录包含 Voice Agent 所有关键告警的运维手册（Runbook）。每个 Runbook 提供：

- **告警描述** - 告警含义和触发条件
- **影响范围** - 对用户和系统的影响
- **诊断步骤** - 如何确认和定位问题
- **处理步骤** - 分步骤解决问题
- **预防措施** - 如何避免再次发生
- **相关资源** - 文档、仪表板、日志链接

## 严重程度分类

### Critical（严重）- 立即处理

需要立即响应，通常意味着服务不可用或严重降级。

| Runbook | 告警名称 | 预计恢复时间 |
|---------|---------|-------------|
| [error-rate.md](error-rate.md) | VoiceAgentHighErrorRate | 15-30 分钟 |
| [service-down.md](service-down.md) | VoiceAgentServiceDown | 5-15 分钟 |
| [redis-down.md](redis-down.md) | VoiceAgentRedisDown | 5-15 分钟 |
| [llm-failures.md](llm-failures.md) | VoiceAgentLLMRequestFailures | 10-30 分钟 |
| [5xx-errors.md](5xx-errors.md) | VoiceAgentHigh5xxRate | 15-30 分钟 |
| [health-check-failing.md](health-check-failing.md) | VoiceAgentHealthCheckFailing | 5-15 分钟 |

### Warning（警告）- 需要关注

需要在合理时间内处理，可能导致性能降级。

| Runbook | 告警名称 | 预计处理时间 |
|---------|---------|-------------|
| [high-latency.md](high-latency.md) | VoiceAgentHighLatency | 30-60 分钟 |
| [low-request-rate.md](low-request-rate.md) | VoiceAgentLowRequestRate | 30-60 分钟 |
| [high-sessions.md](high-sessions.md) | VoiceAgentHighActiveSessions | 1-2 小时 |
| [low-cache-hit.md](low-cache-hit.md) | VoiceAgentLowCacheHitRate | 1-2 小时 |

## 快速响应流程

### 1. 告警接收（0-1 分钟）

```
收到告警 → 确认严重程度 → 识别影响范围
```

**行动**:
- 检查 Slack/Email 通知
- 访问 Alertmanager: http://localhost:9093
- 查看告警详情和标签

### 2. 初步诊断（1-5 分钟）

```
查看仪表板 → 检查日志 → 确认问题范围
```

**工具**:
- Grafana Dashboard: http://localhost:3000
- Prometheus: http://localhost:9090/alerts
- Application Logs: `docker-compose logs voice-agent`

### 3. 问题处理（5-30 分钟）

```
执行 Runbook → 验证修复 → 监控恢复
```

**步骤**:
- 打开对应的 Runbook
- 按照步骤执行诊断和修复
- 验证告警解除
- 记录处理过程

### 4. 事后分析（告警解除后）

```
记录根因 → 更新文档 → 改进预防
```

**行动**:
- 填写事故报告
- 更新 Runbook（如有改进）
- 调整告警阈值（如需要）
- 实施预防措施

## Runbook 使用指南

### 阅读 Runbook

每个 Runbook 遵循相同的结构：

1. **告警信息** - 基本信息和触发条件
2. **快速检查** - 30 秒内快速验证
3. **诊断步骤** - 详细的问题定位
4. **处理步骤** - 分步骤解决方案
5. **验证修复** - 确认问题已解决
6. **预防措施** - 长期改进建议
7. **相关资源** - 链接和参考

### 执行原则

1. **安全第一** - 不要在生产环境做危险操作
2. **记录一切** - 记录每个命令和结果
3. **通知团队** - 在 Slack 通知开始处理
4. **验证修复** - 确保问题真正解决
5. **更新文档** - 改进 Runbook

### 升级路径

如果 Runbook 无法解决问题：

```
一线支持 (0-15分钟)
    ↓ 无法解决
二线支持 (15-30分钟)
    ↓ 无法解决
技术专家 (30-60分钟)
    ↓ 无法解决
供应商支持 (1+ 小时)
```

## 常用命令速查

### Docker 操作

```bash
# 查看服务状态
docker-compose ps

# 查看服务日志
docker-compose logs -f voice-agent
docker-compose logs -f redis
docker-compose logs -f prometheus

# 重启服务
docker-compose restart voice-agent
docker-compose restart redis

# 查看资源使用
docker stats

# 进入容器
docker exec -it voice-agent sh
docker exec -it voice-agent-redis redis-cli
```

### 日志查询

```bash
# 查看错误日志
docker-compose logs voice-agent | grep -i error

# 查看最近的日志
docker-compose logs --tail=100 voice-agent

# 实时监控日志
docker-compose logs -f voice-agent | grep -i "error\|warning"

# 导出日志用于分析
docker-compose logs voice-agent > voice-agent.log
```

### 健康检查

```bash
# API 健康检查
curl http://localhost:8000/health

# Prometheus 健康检查
curl http://localhost:9090/-/healthy

# Redis 健康检查
docker exec voice-agent-redis redis-cli ping

# 查看 Prometheus 目标状态
curl http://localhost:9090/api/v1/targets
```

### 指标查询

```bash
# 当前错误率
curl -s 'http://localhost:9090/api/v1/query?query=rate(voice_agent_errors_total[5m])'

# 活跃会话数
curl -s 'http://localhost:9090/api/v1/query?query=voice_agent_active_sessions'

# HTTP 请求率
curl -s 'http://localhost:9090/api/v1/query?query=rate(voice_agent_http_requests_total[5m])'
```

## 工具和资源

### 监控仪表板

| 工具 | URL | 用途 |
|------|-----|------|
| Grafana - Overview | http://localhost:3000/d/voice-agent | 应用指标 |
| Grafana - Alerts | http://localhost:3000/d/voice-agent-alerts | 告警状态 |
| Prometheus | http://localhost:9090 | 指标查询 |
| Alertmanager | http://localhost:9093 | 告警管理 |
| Jaeger | http://localhost:16686 | 分布式追踪 |
| Kibana | http://localhost:5601 | 日志分析 |

### 日志查询

```bash
# Loki (通过 Grafana Explore)
{service="voice-agent"} |= "error"
{service="voice-agent"} | json | level="ERROR"

# 追踪查询
{service="voice-agent"} | json | trace_id="<trace-id>"
```

### 常用 PromQL 查询

```promql
# 错误率
rate(voice_agent_errors_total[5m])

# P95 延迟
histogram_quantile(0.95, rate(voice_agent_http_request_duration_seconds_bucket[5m]))

# 5xx 错误率
rate(voice_agent_http_requests_total{status=~"5.."}[5m])

# 缓存命中率
rate(voice_agent_tts_cache_hits_total[5m]) /
(rate(voice_agent_tts_cache_hits_total[5m]) + rate(voice_agent_tts_cache_misses_total[5m]))

# LLM 延迟
histogram_quantile(0.95, rate(voice_agent_llm_request_duration_seconds_bucket[5m]))
```

## 紧急联系方式

### 值班团队

| 角色 | 联系方式 | 响应时间 |
|------|---------|---------|
| 一线支持 | #ops-oncall | 5 分钟 |
| 开发团队 | #dev-team | 15 分钟 |
| LLM 专家 | #llm-team | 15 分钟 |
| 架构师 | 直接电话 | 30 分钟 |

### 外部支持

| 服务 | 联系方式 | SLA |
|------|---------|-----|
| Anthropic API | https://console.anthropic.com/settings/support | 1 小时 |
| AWS Support | AWS Console | 按计划 |
| Docker Support | https://support.docker.com | 按计划 |

## 事故等级定义

### SEV-1（严重）

**定义**: 服务完全不可用或严重降级

**示例**:
- VoiceAgentServiceDown
- VoiceAgentRedisDown
- VoiceAgentHighErrorRate > 50%

**响应**: 立即（5 分钟内）

**通知**: Slack + Email + PagerDuty

### SEV-2（高）

**定义**: 核心功能受影响，但服务可用

**示例**:
- VoiceAgentLLMRequestFailures
- VoiceAgentHigh5xxRate
- VoiceAgentHighLatency 严重

**响应**: 快速（15 分钟内）

**通知**: Slack + Email

### SEV-3（中）

**定义**: 非核心功能受影响

**示例**:
- VoiceAgentLowCacheHitRate
- VoiceAgentHighActiveSessions

**响应**: 合理时间（1 小时内）

**通知**: Slack

## 最佳实践

### 处理告警时

1. **保持冷静** - 慌乱会导致错误
2. **通知团队** - 让其他人知道你在处理
3. **记录操作** - 文档化每个步骤
4. **验证修复** - 确认问题真正解决
5. **事后分析** - 从事故中学习

### 更新 Runbook

当发现以下情况时更新 Runbook：

- 发现新的诊断方法
- 找到更快的解决方案
- 告警触发了但 Runbook 不适用
- 执行步骤有误或过时

### 定期演练

建议每季度进行一次告警演练：

1. 选择一个关键告警
2. 模拟触发条件
3. 按 Runbook 执行
4. 计时和记录
5. 改进流程

## 文档版本

- **版本**: 1.0
- **创建日期**: 2026-01-03
- **最后更新**: 2026-01-03
- **维护者**: Voice Agent Team

## 贡献指南

如需更新或添加 Runbook：

1. 复制现有 Runbook 模板
2. 按照标准格式填写
3. 在实际环境中验证步骤
4. 提交 Pull Request
5. 团队审核后合并

## 相关文档

- [ALERTING_GUIDE.md](../../ALERTING_GUIDE.md) - 告警配置指南
- [OBSERVABILITY.md](../../OBSERVABILITY.md) - 可观测性指南
- [DEPLOYMENT_GUIDE.md](../../DEPLOYMENT_GUIDE.md) - 部署指南
- [ADVANCED_FEATURES.md](../../ADVANCED_FEATURES.md) - 高级功能

---

**紧急情况请立即查看对应的 Runbook！**
