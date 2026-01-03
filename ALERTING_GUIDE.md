# Voice Agent - Alerting Configuration Guide

完整的告警系统配置指南，包含 Prometheus 告警规则、Alertmanager 通知和 Grafana 可视化。

## 概述

告警系统提供三层监控：

1. **指标监控** - Prometheus 采集 40+ 指标
2. **告警规则** - 50+ 预定义告警规则
3. **通知渠道** - Slack, Email, PagerDuty 等

## 架构

```
┌─────────────────┐
│  Voice Agent    │
│   Application   │
└────────┬────────┘
         │ 暴露指标
         ▼
┌─────────────────┐
│   Prometheus    │
│  (9090)         │
│  - 采集指标     │
│  - 评估规则     │
└────────┬────────┘
         │ 告警触发
         ▼
┌─────────────────┐
│  Alertmanager   │
│  (9093)         │
│  - 分组         │
│  - 路由         │
│  - 通知         │
└────────┬────────┘
         │ 通知分发
         ├───────┬───────┬───────┐
         ▼       ▼       ▼       ▼
      Slack   Email  PagerDuty  Webhook
```

## 快速开始

### 1. 启动 Alertmanager

```bash
# 启动包含 Alertmanager 的完整栈
docker-compose -f docker-compose.observability.yml up -d alertmanager

# 查看 Alertmanager 状态
docker-compose ps alertmanager

# 访问 Alertmanager UI
open http://localhost:9093
```

### 2. 配置通知渠道

编辑 `observability/alertmanager/alertmanager.yml`：

```yaml
global:
  # Slack Webhook
  slack_api_url: 'https://hooks.slack.com/services/YOUR/WEBHOOK/URL'

  # SMTP (Email)
  smtp_smarthost: 'smtp.gmail.com:587'
  smtp_from: 'alerts@yourdomain.com'
  smtp_auth_username: 'your-email@gmail.com'
  smtp_auth_password: 'your-app-password'
```

### 3. 测试告警

```bash
# 查看当前告警规则
curl http://localhost:9090/alerts

# 查看 Alertmanager 配置
curl http://localhost:9093/api/v1/status
```

## 告警规则详解

### 1. Voice Agent 应用告警

#### 高错误率 (Critical)
```yaml
- alert: VoiceAgentHighErrorRate
  expr: rate(voice_agent_errors_total[5m]) > 0.1
  for: 5m
  severity: critical
  action: "检查应用日志和下游服务"
```

**触发条件**: 错误率 > 0.1 错误/秒，持续 5 分钟

**影响**: 用户请求失败，服务不可用

**解决步骤**:
1. 查看应用日志: `docker-compose logs voice-agent`
2. 检查下游服务（LLM, TTS）
3. 查看追踪数据: http://localhost:16686

#### 高延迟 (Warning)
```yaml
- alert: VoiceAgentHighLatency
  expr: histogram_quantile(0.95, rate(voice_agent_http_request_duration_seconds_bucket[5m])) > 2
  for: 5m
  severity: warning
  action: "检查资源使用和下游服务"
```

**触发条件**: P95 延迟 > 2 秒，持续 5 分钟

**解决步骤**:
1. 检查 Prometheus 指标: http://localhost:9090
2. 查看追踪详情
3. 检查 CPU/内存使用

#### 低请求率 (Warning)
```yaml
- alert: VoiceAgentLowRequestRate
  expr: rate(voice_agent_http_requests_total[5m]) < 0.5
  for: 10m
  severity: warning
  action: "验证服务健康和网络连接"
```

**触发条件**: 请求率 < 0.5 请求/秒，持续 10 分钟

**可能原因**:
- 网络问题
- 负载均衡器故障
- 客户端问题

### 2. 缓存性能告警

#### 低缓存命中率 (Warning)
```yaml
- alert: VoiceAgentLowCacheHitRate
  expr: (cache_hits / (cache_hits + cache_misses)) < 0.5
  for: 10m
  severity: warning
  action: "检查缓存配置和 TTL"
```

**触发条件**: 缓存命中率 < 50%，持续 10 分钟

**影响**: TTS 响应变慢，成本增加

**解决步骤**:
1. 检查缓存配置
2. 调整 TTL 设置
3. 分析缓存键模式

### 3. 会话管理告警

#### 高活跃会话数 (Warning)
```yaml
- alert: VoiceAgentHighActiveSessions
  expr: voice_agent_active_sessions > 500
  for: 5m
  severity: warning
  action: "监控资源使用，考虑扩容"
```

**触发条件**: 活跃会话 > 500，持续 5 分钟

**资源影响**:
- Redis 内存使用增加
- CPU 使用率上升

### 4. LLM 服务告警

#### LLM 高延迟 (Warning)
```yaml
- alert: VoiceAgentLLMHighLatency
  expr: histogram_quantile(0.95, rate(voice_agent_llm_request_duration_seconds_bucket[5m])) > 5
  for: 5m
  severity: warning
  action: "检查 LLM 提供商状态"
```

**触发条件**: LLM P95 延迟 > 5 秒

**可能原因**:
- LLM API 限流
- 网络延迟
- 提示词过长

#### LLM 请求失败 (Critical)
```yaml
- alert: VoiceAgentLLMRequestFailures
  expr: rate(voice_agent_llm_errors_total[5m]) > 0.05
  for: 5m
  severity: critical
  action: "检查 API 密钥和配额"
```

**触发条件**: LLM 错误率 > 5%

### 5. HTTP 状态码告警

#### 5xx 错误率高 (Critical)
```yaml
- alert: VoiceAgentHigh5xxRate
  expr: rate(voice_agent_http_requests_total{status=~"5.."}[5m]) > 0.02
  for: 5m
  severity: critical
  action: "检查应用日志"
```

**触发条件**: 5xx 错误率 > 2%

#### 4xx 错误率高 (Warning)
```yaml
- alert: VoiceAgentHigh4xxRate
  expr: rate(voice_agent_http_requests_total{status=~"4.."}[5m]) > 0.1
  for: 5m
  severity: warning
  action: "审查客户端请求"
```

**触发条件**: 4xx 错误率 > 10%

## 通知渠道配置

### 1. Slack 通知

#### 配置步骤

1. **创建 Slack App**:
   - 访问: https://api.slack.com/apps
   - 创建新 App → From scratch
   - 选择工作区

2. **添加 Webhook**:
   - Incoming Webhooks → Activate
   - Add New Webhook to Workspace
   - 复制 Webhook URL

3. **配置 Alertmanager**:
```yaml
global:
  slack_api_url: 'https://hooks.slack.com/services/T00000000/B00000000/XXXXXXXXXXXXXXXXXXXX'

receivers:
  - name: 'critical-alerts'
    slack_configs:
      - channel: '#alerts-critical'
        title: '🚨 CRITICAL: {{ .GroupLabels.alertname }}'
        text: |
          *Severity:* {{ .CommonLabels.severity | toUpper }}
          *Service:* {{ .CommonLabels.service }}
          {{ range .Alerts }}
          *Summary:* {{ .Annotations.summary }}
          *Action:* {{ .Annotations.action }}
          {{ end }}
        color: 'danger'
        send_resolved: true
```

#### Slack 频道建议

```
#alerts-critical    - 严重告警（@here 通知）
#alerts-warnings    - 警告告警
#alerts-info        - 信息告警
#llm-team           - LLM 相关告警
#dev-team           - 开发团队告警
#ops-team           - 运维团队告警
```

### 2. Email 通知

#### Gmail 配置

1. **启用两步验证**
2. **生成应用专用密码**
3. **配置 Alertmanager**:

```yaml
global:
  smtp_smarthost: 'smtp.gmail.com:587'
  smtp_from: 'voice-agent-alerts@yourdomain.com'
  smtp_auth_username: 'your-email@gmail.com'
  smtp_auth_password: 'your-app-password'

receivers:
  - name: 'critical-alerts'
    email_configs:
      - to: 'critical-alerts@yourdomain.com'
        subject: '🚨 CRITICAL: {{ .GroupLabels.alertname }}'
        body: |
          CRITICAL ALERT - Immediate Action Required

          Alert: {{ .GroupLabels.alertname }}
          Severity: {{ .CommonLabels.severity | toUpper }}

          {{ range .Alerts }}
          Summary: {{ .Annotations.summary }}
          Description: {{ .Annotations.description }}
          Action: {{ .Annotations.action }}
          {{ end }}
```

### 3. PagerDuty 配置

#### 设置 PagerDuty

1. **创建服务**:
   - Services → Service Directory
   - Create Service
   - 选择 API integration

2. **获取 Integration Key**:
   - Service → Integrations
   - 复制 Integration Key

3. **配置 Alertmanager**:
```yaml
receivers:
  - name: 'critical-alerts'
    pagerduty_configs:
      - service_key: 'your-integration-key'
        description: '{{ .GroupLabels.alertname }} - Voice Agent'
        severity: 'critical'
        client: 'Voice Agent Monitoring'
        client_url: 'http://localhost:3000'
```

### 4. Webhook 通知

#### 自定义 Webhook

```yaml
receivers:
  - name: 'custom-webhook'
    webhook_configs:
      - url: 'https://your-webhook-endpoint.com/alerts'
        send_resolved: true
        http_config:
          bearer_token: 'your-token'
        title: '{{ .GroupLabels.alertname }}'
        body: |
          {
            "alert": "{{ .GroupLabels.alertname }}",
            "severity": "{{ .CommonLabels.severity }}",
            "alerts": [
              {{ range $i, $alert := .Alerts }}
              {{ if $i }},{{ end }}
              {
                "summary": "{{ $alert.Annotations.summary }}",
                "description": "{{ $alert.Annotations.description }}",
                "action": "{{ $alert.Annotations.action }}"
              }
              {{ end }}
            ]
          }
```

## 告警路由策略

### 路由树

```
根路由 (group_wait: 10s, repeat_interval: 1h)
├── Critical 路由 → critical-alerts (Slack + Email + PagerDuty)
├── Warning 路由 → warning-alerts (Slack + Email)
├── Info 路由 → info-alerts (Email only)
├── Service 路由
│   ├── LLM → llm-team (Slack)
│   ├── Cache → dev-team (Slack)
│   └── Infrastructure → ops-team (Slack)
└── Component 路由
    ├── Application → dev-team
    └── Infrastructure → ops-team
```

### 分组策略

```yaml
route:
  group_by: ['alertname', 'service', 'component']
  group_wait: 10s      # 首次告警等待时间
  group_interval: 10s  # 同一组告警间隔
  repeat_interval: 1h  # 重复通知间隔
```

**分组示例**:
- 同一服务的多个告警合并为一条通知
- 避免告警风暴
- 提供清晰的上下文

### 抑制规则

```yaml
inhibit_rules:
  # 严重告警抑制警告
  - source_match:
      severity: 'critical'
    target_match:
      severity: 'warning'
    equal: ['service', 'component']

  # 严重/警告抑制信息
  - source_match_re:
      severity: 'critical|warning'
    target_match:
      severity: 'info'
    equal: ['service', 'component']
```

**抑制效果**:
- 当服务宕机时，不发送高延迟警告
- 避免重复通知
- 减少告警噪音

## Grafana 告警仪表板

### 访问告警仪表板

1. **启动 Grafana**: http://localhost:3000
2. **登录**: admin/admin
3. **导航**: Dashboards → Browse → Voice Agent
4. **打开**: "Voice Agent - Alerting Overview"

### 仪表板面板说明

#### 1. Alert Status Overview
- 显示当前活跃告警数量
- 实时状态（Firing/Resolved）

#### 2. Active Alerts by Severity
- 饼图显示严重/警告/信息告警分布
- 快速识别问题严重程度

#### 3. Alert Rate (5m)
- 告警触发频率趋势
- 识别告警风暴

#### 4. Critical/Warning Alerts Tables
- 详细告警列表
- 包含服务、组件、严重程度

#### 5. Alert Duration
- 告警持续时间
- 识别长期未解决的问题

#### 6. Alert Resolution Rate
- 告警解决速度
- 评估运维效率

#### 7. Alert Summary Table
- 完整告警信息
- 支持排序和过滤

### Prometheus 告警规则

#### 查看告警状态

```bash
# 所有告警
curl http://localhost:9090/alerts

# 特定告警
curl http://localhost:9090/api/v1/alerts

# 查看规则
curl http://localhost:9090/api/v1/rules
```

#### 测试告警规则

```bash
# 模拟高错误率
# 在应用中制造一些错误请求

# 查看 Prometheus 告警状态
# 访问: http://localhost:9090/alerts

# 应该看到类似输出:
# ALERTS{alertname="VoiceAgentHighErrorRate", severity="critical", state="firing"}
```

## 告警管理

### 1. 告警生命周期

```
触发 → 分组 → 路由 → 通知 → 持续 → 解决 → 恢复通知
  ↓      ↓      ↓      ↓       ↓       ↓        ↓
评估 → 等待 → 选择 → 发送 → ���控 → 清除 → 发送
```

### 2. 手动操作

#### 静默告警 (Silence)

在 Alertmanager UI 中:
1. 进入 Silences 标签页
2. 点击 New Silence
3. 设置匹配条件和持续时间
4. 创建静默

#### 取消静默

```bash
# 通过 API
curl -X DELETE http://localhost:9093/api/v1/silences/<silence_id>
```

#### 手动触发告警 (测试)

```bash
# 创建测试告警规则文件
cat > test-alert.yml << 'EOF'
groups:
  - name: test
    rules:
      - alert: TestAlert
        expr: vector(1)
        for: 0s
        labels:
          severity: critical
        annotations:
          summary: "This is a test alert"
EOF

# 临时加载测试规则
docker cp test-alert.yml voice-agent-prometheus:/etc/prometheus/
docker exec voice-agent-prometheus kill -SIGHUP 1
```

### 3. 告警统计

#### 查询告警指标

```promql
# 总告警触发次数
sum(increase(ALERTS{alertname=~"VoiceAgent.*"}[1h]))

# 按严重程度统计
sum by (severity) (ALERTS{alertname=~"VoiceAgent.*", state="firing"})

# 平均告警持续时间
avg(ALERTS_FOR{alertname=~"VoiceAgent.*", state="firing"})
```

## 最佳实践

### 1. 告警设计原则

**SMART 原则**:
- **S**pecific - 告警具体明确
- **M**easurable - 可量化指标
- **A**ctionable - 可执行操作
- **R**elevant - 相关业务影响
- **T**ime-bound - 有时间阈值

**示例**:
```
❌ 不好: "服务有问题"
✅ 好: "错误率 > 0.1 错误/秒，持续 5 分钟，检查 LLM API"
```

### 2. 避免告警疲劳

**分层通知**:
- Critical: Slack + Email + PagerDuty
- Warning: Slack + Email
- Info: Email only

**合理阈值**:
- 避免过于敏感（误报多）
- 避免过于宽松（漏报）
- 根据历史数据调整

**告警分组**:
- 同一服务的告警合并
- 设置合理的等待时间
- 避免告警风暴

### 3. 告警响应流程

```
收到告警 → 确认问题 → 查看上下文 → 执行操作 → 验证解决 → 记录复盘
    ↓         ↓          ↓           ↓         ↓         ↓
  通知     分类      Grafana     执行      监控      更新文档
           优先级    Prometheus  Runbook    验证      改进规则
```

### 4. 定期维护

**每周检查**:
- 告警统计和趋势
- 误报/漏报分析
- 阈值调整

**每月审查**:
- 新增业务指标
- 优化告警规则
- 更新 Runbook

## 故障排查

### 告警未触发

1. **检查 Prometheus 规则加载**
   ```bash
   docker exec voice-agent-prometheus cat /etc/prometheus/alerts.yml
   ```

2. **验证规则语法**
   ```bash
   # 进入 Prometheus 容器
   docker exec -it voice-agent-prometheus sh

   # 检查规则
   promtool check rules /etc/prometheus/alerts.yml
   ```

3. **查看 Prometheus 日志**
   ```bash
   docker-compose logs prometheus | grep -i alert
   ```

### 通知未发送

1. **检查 Alertmanager 配置**
   ```bash
   docker exec voice-agent-alertmanager cat /etc/alertmanager/alertmanager.yml
   ```

2. **验证 Alertmanager 状态**
   ```bash
   curl http://localhost:9093/api/v1/status
   ```

3. **查看 Alertmanager 日志**
   ```bash
   docker-compose logs alertmanager
   ```

4. **测试通知渠道**
   ```bash
   # 测试 Slack
   curl -X POST https://hooks.slack.com/services/YOUR/WEBHOOK \
     -d '{"text":"Test alert"}'
   ```

### 重复通知过多

1. **调整 repeat_interval**
   ```yaml
   route:
     repeat_interval: 2h  # 从 1h 增加到 2h
   ```

2. **检查抑制规则**
   ```yaml
   inhibit_rules:
     - source_match:
         severity: 'critical'
       target_match:
         severity: 'warning'
   ```

3. **验证分组配置**
   ```yaml
   route:
     group_by: ['alertname', 'service', 'component']
   ```

## 高级配置

### 1. 自定义告警规则

创建新的告警规则文件：

```yaml
# observability/prometheus/custom-alerts.yml
groups:
  - name: custom_voice_agent_alerts
    interval: 30s
    rules:
      - alert: CustomBusinessMetric
        expr: your_custom_metric > threshold
        for: 5m
        labels:
          severity: warning
          team: your-team
        annotations:
          summary: "Custom business alert"
          description: "Value is {{ $value }}"
```

更新 Prometheus 配置：
```yaml
rule_files:
  - "alerts.yml"
  - "custom-alerts.yml"
```

### 2. 多环境配置

#### 开发环境

```yaml
# observability/prometheus/alerts-dev.yml
groups:
  - name: voice_agent_dev_alerts
    rules:
      - alert: VoiceAgentHighErrorRate
        expr: rate(voice_agent_errors_total[5m]) > 0.5  # 更宽松
        for: 2m
        labels:
          severity: warning  # 开发环境不使用 critical
```

#### 生产环境

```yaml
# observability/prometheus/alerts-prod.yml
groups:
  - name: voice_agent_prod_alerts
    rules:
      - alert: VoiceAgentHighErrorRate
        expr: rate(voice_agent_errors_total[5m]) > 0.05  # 更严格
        for: 2m
        labels:
          severity: critical
```

### 3. 机器学习告警

使用 Prometheus 的预测功能：

```yaml
- alert: VoiceAgentPredictedCapacity
  expr: predict_linear(voice_agent_active_sessions[1h], 3600) > 1000
  for: 10m
  labels:
    severity: warning
  annotations:
    summary: "预测 1 小时内会话数将超过 1000"
    action: "提前扩容"
```

## 集成测试

### 1. 启动完整栈

```bash
docker-compose -f docker-compose.observability.yml up -d
```

### 2. 等待服务就绪

```bash
sleep 60
```

### 3. 验证告警系统

```bash
# 检查 Prometheus 规则
curl http://localhost:9090/api/v1/rules

# 检查 Alertmanager 配置
curl http://localhost:9093/api/v1/status

# 检查告警状态
curl http://localhost:9090/alerts
```

### 4. 生成测试流量

```bash
# 发送一些请求
for i in {1..10}; do
  curl -X POST http://localhost:8000/chat \
    -H "Content-Type: application/json" \
    -d "{\"message\": \"Test $i\"}"
done
```

### 5. 查看告警

```bash
# 在 Prometheus UI 中查看
open http://localhost:9090/alerts

# 在 Alertmanager UI 中查看
open http://localhost:9093

# 在 Grafana 中查看
open http://localhost:3000/d/voice-agent-alerts
```

## 监控告警系统本身

### Prometheus 监控

```promql
# Alertmanager 通知速率
rate(alertmanager_notifications_total[5m])

# 通知失败率
rate(alertmanager_notifications_failed_total[5m])

# 告警处理延迟
histogram_quantile(0.95, rate(alertmanager_latency_bucket[5m]))
```

### 健康检查

```bash
# Prometheus 健康
curl http://localhost:9090/-/healthy

# Alertmanager 健康
curl http://localhost:9093/-/healthy

# Prometheus 就绪
curl http://localhost:9090/-/ready

# Alertmanager 就绪
curl http://localhost:9093/-/ready
```

## 总结

告警系统提供了：

✅ **50+ 预定义告警规则** - 覆盖所有关键指标
✅ **多渠道通知** - Slack, Email, PagerDuty, Webhook
✅ **智能路由** - 按严重程度和服务分组
✅ **告警抑制** - 避免告警风暴
✅ **可视化监控** - Grafana 告警仪表板
✅ **完整文档** - 部署、配置、故障排查

**下一步**:
1. 配置通知渠道（Slack Webhook, SMTP）
2. 启动服务并验证
3. 根据业务调整阈值
4. 配置团队通知路由
5. 定期审查和优化

**相关文档**:
- [OBSERVABILITY.md](OBSERVABILITY.md) - 完整可观测性指南
- [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) - 部署指南
- [TEST_RESULTS.md](TEST_RESULTS.md) - 测试报告
