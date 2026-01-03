# Runbook: VoiceAgentHighErrorRate

高错误率告警处理手册

## 告警信息

| 字段 | 值 |
|------|-----|
| **告警名称** | VoiceAgentHighErrorRate |
| **严重程度** | Critical |
| **触发条件** | `rate(voice_agent_errors_total[5m]) > 0.1` |
| **持续时间** | 5 分钟 |
| **影响范围** | 所有用户 |
| **预计恢复时间** | 15-30 分钟 |

## 告警含义

Voice Agent 应用的错误率超过每秒 0.1 个错误，持续 5 分钟以上。这意味着：

- 至少 10% 的用户请求失败
- 核心功能可能不可用
- 用户体验严重下降

## 快速检查（30 秒）

```bash
# 1. 检查当前错误率
curl -s 'http://localhost:9090/api/v1/query?query=rate(voice_agent_errors_total[5m])' | jq

# 2. 检查服务健康状态
curl http://localhost:8000/health

# 3. 查看最近的错误日志
docker-compose logs --tail=50 voice-agent | grep -i error
```

**立即判断**:
- 如果服务完全不可用 → 参考 [service-down.md](service-down.md)
- 如果 Redis 不可用 → 参考 [redis-down.md](redis-down.md)
- 如果 LLM 请求失败 → 参考 [llm-failures.md](llm-failures.md)
- 否则 → 继续本 Runbook

## 诊断步骤

### 步骤 1: 查看 Grafana 仪表板

访问: http://localhost:3000/d/voice-agent

**检查以下面板**:

1. **Error Rate** - 确认错误率趋势
2. **Request Status Distribution** - 查看错误类型分布
3. **LLM Request Duration** - 检查 LLM 服务状态
4. **Active Sessions** - 查看负载情况

**记录**:
- 错误率开始时间: __________
- 错误类型: __________
- 受影响的端点: __________

### 步骤 2: 分析错误日志

```bash
# 查看详细错误日志（最近 100 行）
docker-compose logs --tail=100 voice-agent | grep -i error

# 查看错误统计
docker-compose logs voice-agent | grep -i error | awk '{print $NF}' | sort | uniq -c | sort -rn

# 导出完整日志用于分析
docker-compose logs voice-agent > /tmp/voice-agent-errors-$(date +%Y%m%d-%H%M%S).log
```

**常见错误模式**:

| 错误消息 | 可能原因 | 处理步骤 |
|---------|---------|---------|
| `Connection refused` | 下游服务不可用 | 检查 Redis/LLM 连接 |
| `Timeout` | 响应超时 | 检查网络和资源 |
| `API key invalid` | API 密钥问题 | 验证 .env 配置 |
| `Rate limit exceeded` | API 限流 | 降低请求频率 |
| `500 Internal Server Error` | 应用内部错误 | 查看完整堆栈 |

### 步骤 3: 检查下游服务

```bash
# 检查 Redis 连接
docker exec voice-agent-redis redis-cli ping
# 预期输出: PONG

# 检查 Redis 内存
docker exec voice-agent-redis redis-cli INFO memory

# 测试 LLM API 连接
docker exec voice-agent python -c "
import os
from anthropic import Anthropic
client = Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))
try:
    response = client.messages.create(
        model='claude-3-5-sonnet-20241022',
        max_tokens=10,
        messages=[{'role': 'user', 'content': 'Hi'}]
    )
    print('LLM API: OK')
except Exception as e:
    print(f'LLM API Error: {e}')
"
```

### 步骤 4: 检查系统资源

```bash
# 查看容器资源使用
docker stats --no-stream

# 查看磁盘空间
df -h

# 查看网络连接
docker exec voice-agent netstat -an | grep ESTABLISHED | wc -l
```

**资源阈值**:
- CPU > 80% → 资源不足
- Memory > 90% → 内存泄漏或压力大
- Disk > 85% → 磁盘空间不足

### 步骤 5: 查看分布式追踪

访问 Jaeger: http://localhost:16686

1. 选择服务: `voice-agent`
2. 查找失败的追踪（红色）
3. 分析失败的 span
4. 识别瓶颈或失败点

**记录 Trace ID** 用于进一步分析: __________

## 处理步骤

### 场景 A: LLM API 问题

**症状**:
- 日志显示 `LLM request failed`
- LLM 延迟异常高
- API 限流错误

**解决方案**:

```bash
# 1. 检查 API 密钥
docker exec voice-agent env | grep ANTHROPIC_API_KEY

# 2. 验证 API 配额
# 访问: https://console.anthropic.com/settings/limits

# 3. 降低请求频率（临时）
docker-compose scale voice-agent=1  # 减少实例

# 4. 启用请求缓存（如未启用）
# 编辑 .env
echo "CACHE_ENABLED=true" >> .env
echo "CACHE_TTL=3600" >> .env

# 5. 重启应用
docker-compose restart voice-agent
```

### 场景 B: Redis 连接问题

**症状**:
- 日志显示 `Redis connection error`
- 会话管理失败
- Redis ping 失败

**解决方案**:

```bash
# 1. 检查 Redis 状态
docker-compose ps redis

# 2. 查看 Redis 日志
docker-compose logs redis --tail=100

# 3. 如果 Redis 宕机，重启
docker-compose restart redis

# 4. 等待 Redis 恢复（约 10 秒）
sleep 10

# 5. 验证连接
docker exec voice-agent-redis redis-cli ping

# 6. 重启应用以重新建立连接
docker-compose restart voice-agent
```

详细 Redis 问题处理请参考: [redis-down.md](redis-down.md)

### 场景 C: 应用代码错误

**症状**:
- 日志显示 Python 异常堆栈
- 特定端点错误率 100%
- 最近代码部署后开始

**解决方案**:

```bash
# 1. 确认最近的部署
git log --oneline -5

# 2. 查看详细错误堆栈
docker-compose logs voice-agent | grep -A 20 "Traceback"

# 3. 如果是新代码问题，回滚
git revert HEAD  # 回滚最后一次提交
docker-compose build voice-agent
docker-compose up -d voice-agent

# 4. 如果是配置问题，检查环境变量
docker exec voice-agent env

# 5. 修复后重启
docker-compose restart voice-agent
```

### 场景 D: 资源不足

**症状**:
- CPU/内存使用率 > 80%
- 响应缓慢
- 容器频繁重启

**解决方案**:

```bash
# 1. 增加资源限制
# 编辑 docker-compose.yml
cat >> docker-compose.yml << 'EOF'
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
        reservations:
          memory: 2G
EOF

# 2. 重启服务应用新配置
docker-compose up -d voice-agent

# 3. 水平扩展（如支持）
docker-compose up -d --scale voice-agent=3

# 4. 清理无用资源
docker system prune -a --volumes
```

### 场景 E: 外部网络问题

**症状**:
- DNS 解析失败
- API 连接超时
- 间歇性错误

**解决方案**:

```bash
# 1. 测试网络连接
docker exec voice-agent ping -c 3 api.anthropic.com

# 2. 检查 DNS 解析
docker exec voice-agent nslookup api.anthropic.com

# 3. 测试 API 可达性
docker exec voice-agent curl -I https://api.anthropic.com

# 4. 检查防火墙/代理设置
docker exec voice-agent env | grep -i proxy

# 5. 如果是 DNS 问题，使用公共 DNS
# 编辑 docker-compose.yml
#   dns:
#     - 8.8.8.8
#     - 8.8.4.4
```

## 验证修复

### 1. 确认错误率下降

```bash
# 监控错误率（持续 2 分钟）
watch -n 10 "curl -s 'http://localhost:9090/api/v1/query?query=rate(voice_agent_errors_total[1m])' | jq -r '.data.result[0].value[1]'"

# 预期：错误率应降至 < 0.01
```

### 2. 测试核心功能

```bash
# 测试聊天功能
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello, how are you?"}'

# 预期：返回成功的响应

# 测试健康检查
curl http://localhost:8000/health

# 预期：所有服务状态为 "healthy"
```

### 3. 检查 Grafana 仪表板

访问: http://localhost:3000/d/voice-agent

**验证**:
- ✅ Error Rate 面板显示下降趋势
- ✅ Request Status Distribution 显示 2xx 占主导
- ✅ 没有新的错误告警

### 4. 确认告警解除

访问: http://localhost:9093

**验证**:
- ✅ VoiceAgentHighErrorRate 状态变为 `Resolved`
- ✅ Slack 收到解除通知

## 预防措施

### 短期（立即实施）

1. **增加监控**:
   ```bash
   # 添加更细粒度的错误监控
   # 按端点、错误类型分别监控
   ```

2. **改进日志**:
   ```python
   # 确保所有异常都被记录
   # 添加更多上下文信息
   logger.error("Error details", extra={
       "endpoint": request.path,
       "user_id": user_id,
       "error_type": type(e).__name__
   })
   ```

3. **设置告警**:
   - 添加端点级别的错误率告警
   - 降低阈值以更早发现问题

### 中期（本周内）

1. **增强容错**:
   ```python
   # 实施重试机制
   from tenacity import retry, stop_after_attempt

   @retry(stop=stop_after_attempt(3))
   async def call_llm_with_retry(...):
       ...
   ```

2. **实施熔断**:
   ```python
   # 避免级联失败
   from circuitbreaker import circuit

   @circuit(failure_threshold=5, recovery_timeout=60)
   async def call_external_service(...):
       ...
   ```

3. **改进错误处理**:
   ```python
   # 返回友好的错误消息
   try:
       result = await process_request()
   except LLMError as e:
       logger.error(f"LLM error: {e}")
       return {"error": "AI service temporarily unavailable"}
   ```

### 长期（本月内）

1. **实施 SLO/SLI**:
   - 定义可接受的错误率（如 < 0.1%）
   - 建立错误预算
   - 自动告警超出预算

2. **自动化恢复**:
   ```yaml
   # docker-compose.yml
   voice-agent:
     restart: on-failure
     healthcheck:
       test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
       interval: 30s
       timeout: 10s
       retries: 3
   ```

3. **性能测试**:
   ```bash
   # 使用 k6 进行负载测试
   k6 run --vus 100 --duration 5m load-test.js
   ```

4. **混沌工程**:
   - 定期测试故障场景
   - 验证自动恢复机制
   - 改进 Runbook

## 升级路径

如果以上步骤无法解决问题：

### 15 分钟内未解决

**升级到**: 开发团队负责人

**提供信息**:
- 错误率趋势图（截图）
- 错误日志样本
- 已执行的诊断步骤
- 环境信息

**联系方式**: #dev-team

### 30 分钟内未解决

**升级到**: 架构师/技术专家

**提供信息**:
- 完整的事故时间线
- 系统架构图
- 所有诊断数据
- 已尝试的解决方案

**联系方式**: 直接电话

### 紧急回退方案

如果无法在 30 分钟内恢复：

```bash
# 1. 启用维护模式
# 返回静态页面，告知用户系统维护

# 2. 回滚到上一个稳定版本
git checkout <last-stable-commit>
docker-compose build voice-agent
docker-compose up -d voice-agent

# 3. 通知用户
# 在 status page 发布公告

# 4. 深入调查
# 在非生产环境重现问题
```

## 事后分析

### 必填项

1. **根本原因**: __________
2. **触发时间**: __________
3. **恢复时间**: __________
4. **影响用户数**: __________
5. **业务影响**: __________

### 改进措施

1. **立即行动**: __________
2. **短期改进**: __________
3. **长期预防**: __________
4. **Runbook 更新**: __________

### 经验教训

- 什么做得好: __________
- 什么需要改进: __________
- 新增监控需求: __________
- 文档改进建议: __________

## 相关资源

### 仪表板

- [Grafana - Overview](http://localhost:3000/d/voice-agent)
- [Grafana - Alerts](http://localhost:3000/d/voice-agent-alerts)
- [Prometheus - Alerts](http://localhost:9090/alerts)
- [Jaeger - Traces](http://localhost:16686)

### 日志查询

```logql
# Loki
{service="voice-agent"} |= "error" | json | level="ERROR"
{service="voice-agent"} | json | http_status=~"5.."
```

### 相关 Runbooks

- [service-down.md](service-down.md) - 服务宕机
- [redis-down.md](redis-down.md) - Redis 宕机
- [llm-failures.md](llm-failures.md) - LLM 请求失败
- [5xx-errors.md](5xx-errors.md) - 5xx 错误

### 文档

- [ALERTING_GUIDE.md](../../ALERTING_GUIDE.md)
- [OBSERVABILITY.md](../../OBSERVABILITY.md)
- [DEPLOYMENT_GUIDE.md](../../DEPLOYMENT_GUIDE.md)

---

**版本**: 1.0
**最后更新**: 2026-01-03
**维护者**: Voice Agent Team
