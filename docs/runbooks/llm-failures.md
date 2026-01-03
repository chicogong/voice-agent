# Runbook: VoiceAgentLLMRequestFailures

LLM 请求失败告警处理手册

## 告警信息

| 字段 | 值 |
|------|-----|
| **告警名称** | VoiceAgentLLMRequestFailures |
| **严重程度** | Critical |
| **触发条件** | `rate(voice_agent_llm_errors_total[5m]) > 0.05` |
| **持续时间** | 5 分钟 |
| **影响范围** | AI 对话功能不可用 |
| **预计恢复时间** | 10-30 分钟 |

## 告警含义

LLM (Claude) API 请求失败率超过 5%，可能原因：
- API 密钥无效或过期
- API 配额耗尽或限流
- 网络连接问题
- Anthropic 服务故障
- 请求参数错误

## 快速检查（30 秒）

```bash
# 1. 检查 LLM 错误率
docker-compose logs voice-agent | grep -i "llm.*error" | tail -20

# 2. 测试 API 密钥
docker exec voice-agent python -c "
import os
print('API Key:', os.getenv('ANTHROPIC_API_KEY')[:10] + '...')
"

# 3. 查看 Grafana LLM 面板
# http://localhost:3000/d/voice-agent
# 检查 LLM Request Duration 和 LLM Token Usage
```

## 诊断步骤

### 步骤 1: 分析错误日志

```bash
# 查看详细错误
docker-compose logs voice-agent | grep -A 5 "llm.*error"

# 常见错误模式：
# - "invalid_api_key" → API 密钥问题
# - "rate_limit_exceeded" → 限流
# - "overloaded_error" → Anthropic 过载
# - "timeout" → 网络/延迟问题
# - "invalid_request_error" → 请求参数错误
```

### 步骤 2: 检查 API 状态

```bash
# 1. 访问 Anthropic 状态页
curl -s https://status.anthropic.com/api/v2/status.json | jq

# 2. 测试 API 连接
docker exec voice-agent curl -I https://api.anthropic.com

# 3. 检查 API 配额（需要访问控制台）
# https://console.anthropic.com/settings/limits
```

### 步骤 3: 验证配置

```bash
# 检查环境变量
docker exec voice-agent env | grep -E "ANTHROPIC|LLM|MODEL"

# 必需配置：
# ANTHROPIC_API_KEY=sk-ant-...
# LLM_PROVIDER=anthropic
# LLM_MODEL=claude-3-5-sonnet-20241022
```

## 处理步骤

### 场景 A: API 密钥无效

**症状**:
- 日志: `invalid_api_key`
- 所有 LLM 请求失败
- 401 Unauthorized 错误

**解决方案**:

```bash
# 1. 验证 .env 文件
cat .env | grep ANTHROPIC_API_KEY

# 2. 检查密钥格式
# 应该是: sk-ant-api03-...

# 3. 测试密钥有效性
docker exec voice-agent python << 'EOF'
import os
from anthropic import Anthropic

client = Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))
try:
    response = client.messages.create(
        model='claude-3-5-sonnet-20241022',
        max_tokens=10,
        messages=[{'role': 'user', 'content': 'Hi'}]
    )
    print('✓ API Key is valid')
except Exception as e:
    print(f'✗ API Key error: {e}')
EOF

# 4. 如果密钥无效，更新
# 访问: https://console.anthropic.com/settings/keys
# 生成新密钥并更新 .env
nano .env  # 更新 ANTHROPIC_API_KEY

# 5. 重启应用
docker-compose restart voice-agent
```

### 场景 B: API 限流

**症状**:
- 日志: `rate_limit_exceeded`
- 间歇性失败
- 高峰时段更严重

**解决方案**:

```bash
# 1. 确认限流原因
docker-compose logs voice-agent | grep "rate_limit" | head -20

# 2. 检查当前请求速率
curl -s 'http://localhost:9090/api/v1/query?query=rate(voice_agent_llm_requests_total[1m])'

# 3. 临时降低请求频率
# 方案 1: 减少实例数
docker-compose scale voice-agent=1

# 方案 2: 实施客户端限流
# 编辑 backend/config.py
# rate_limit_requests: int = 30  # 降低限制

# 4. 实施请求队列
# 编辑 backend/llm_service.py
# 添加请求排队逻辑

# 5. 联系 Anthropic 提升配额
# https://console.anthropic.com/settings/limits

# 6. 重启应用
docker-compose restart voice-agent
```

### 场景 C: Anthropic 服务故障

**症状**:
- 日志: `overloaded_error` 或 `service_unavailable`
- Anthropic 状态页显示故障
- 所有区域都受影响

**解决方案**:

```bash
# 1. 确认 Anthropic 状态
curl -s https://status.anthropic.com/api/v2/status.json | \
  jq '.status.indicator'

# 2. 如果是 Anthropic 故障，实施降级策略

# 方案 1: 启用缓存响应
# 编辑 .env
echo "LLM_CACHE_ENABLED=true" >> .env
echo "LLM_CACHE_TTL=86400" >> .env  # 24小时

# 方案 2: 切换到备用 LLM（如果配置）
# 编辑 .env
# LLM_PROVIDER=openai
# LLM_MODEL=gpt-4

# 方案 3: 返回预定义响应
# 编辑 backend/llm_service.py
# 实施降级逻辑

# 3. 通知用户
# 在应用中显示服务降级提示

# 4. 监控 Anthropic 状态恢复
# 访问: https://status.anthropic.com

# 5. 恢复后切换回正常模式
docker-compose restart voice-agent
```

### 场景 D: 网络问题

**症状**:
- 日志: `timeout` 或 `connection_error`
- 延迟异常高
- 间歇性失败

**解决方案**:

```bash
# 1. 测试网络连接
docker exec voice-agent ping -c 5 api.anthropic.com
docker exec voice-agent curl -w "@-" -o /dev/null -s https://api.anthropic.com << 'EOF'
time_namelookup:  %{time_namelookup}\n
time_connect:     %{time_connect}\n
time_starttransfer: %{time_starttransfer}\n
time_total:       %{time_total}\n
EOF

# 2. 检查 DNS 解析
docker exec voice-agent nslookup api.anthropic.com

# 3. 如果 DNS 问题，配置可靠 DNS
# docker-compose.yml
#   dns:
#     - 8.8.8.8
#     - 1.1.1.1

# 4. 增加超时时间
# backend/config.py
# llm_timeout: int = 60  # 从 30 增加到 60

# 5. 检查代理设置
docker exec voice-agent env | grep -i proxy

# 6. 重启应用
docker-compose restart voice-agent
```

### 场景 E: 请求参数错误

**症状**:
- 日志: `invalid_request_error`
- 特定类型请求失败
- 错误信息指向参数问题

**解决方案**:

```bash
# 1. 查看详细错误消息
docker-compose logs voice-agent | grep "invalid_request" -A 10

# 2. 常见参数问题：
# - max_tokens 超过限制
# - 无效的 model 名称
# - messages 格式错误

# 3. 验证配置
docker exec voice-agent python -c "
from backend.config import settings
print('Model:', settings.llm_model)
print('Max tokens:', settings.max_tokens)
"

# 4. 修复配置
# 编辑 .env 或 backend/config.py
# LLM_MODEL=claude-3-5-sonnet-20241022  # 正确的模型名
# MAX_TOKENS=4096  # 合理的值

# 5. 验证修复
docker exec voice-agent python << 'EOF'
from backend.services.llm_service import llm_service
import asyncio

async def test():
    result = await llm_service.chat([
        {"role": "user", "content": "test"}
    ])
    print(f"✓ LLM request successful: {result[:50]}...")

asyncio.run(test())
EOF

# 6. 重启应用
docker-compose restart voice-agent
```

## 验证修复

```bash
# 1. 测试 LLM 请求
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello, how are you?"}'
# 应返回 AI 响应

# 2. 检查错误率
curl -s 'http://localhost:9090/api/v1/query?query=rate(voice_agent_llm_errors_total[5m])' | \
  jq -r '.data.result[0].value[1]'
# 应 < 0.01

# 3. 监控 LLM 延迟
curl -s 'http://localhost:9090/api/v1/query?query=histogram_quantile(0.95,rate(voice_agent_llm_request_duration_seconds_bucket[5m]))' | \
  jq -r '.data.result[0].value[1]'
# 应 < 5.0

# 4. 验证 Grafana 仪表板
# http://localhost:3000/d/voice-agent
# LLM Request Duration 应恢复正常

# 5. 确认告警解除
# http://localhost:9093
# VoiceAgentLLMRequestFailures 应为 Resolved
```

## 预防措施

### 立即实施

1. **实施请求重试**:
   ```python
   from tenacity import retry, wait_exponential, stop_after_attempt

   @retry(
       wait=wait_exponential(multiplier=1, min=2, max=10),
       stop=stop_after_attempt(3)
   )
   async def call_llm_with_retry(...):
       ...
   ```

2. **添加熔断器**:
   ```python
   from circuitbreaker import circuit

   @circuit(failure_threshold=5, recovery_timeout=60)
   async def call_llm(...):
       ...
   ```

3. **监控 API 配额**:
   - 定期检查使用情况
   - 设置配额告警

### 本周内

1. **实施缓存**:
   ```python
   # 缓存常见请求
   from functools import lru_cache

   @lru_cache(maxsize=1000)
   def get_cached_response(prompt: str):
       ...
   ```

2. **添加降级策略**:
   ```python
   if llm_service_degraded:
       return fallback_response
   ```

3. **配置多个 API 密钥**:
   ```python
   # 轮询使用多个密钥
   api_keys = [key1, key2, key3]
   ```

### 本月内

1. **实施备用 LLM**:
   - 配置 OpenAI 作为备用
   - 自动切换逻辑

2. **优化提示词**:
   - 减少 Token 使用
   - 提高响应质量
   - 降低成本

3. **建立 SLA 监控**:
   - 定义可接受的失败率
   - 自动告警和降级

## 升级路径

### 10 分钟内未解决

升级到: LLM 团队专家

提供:
- 错误日志（最近 1000 行）
- API 配额状态截图
- 网络诊断结果
- Grafana 仪表板截图

### 30 分钟内未解决

联系 Anthropic 支持:
- 支持页面: https://console.anthropic.com/settings/support
- 提供: 组织 ID, 错误日志, 时间范围
- 紧急情况说明业务影响

## 相关资源

- [Anthropic API Documentation](https://docs.anthropic.com/claude/reference)
- [Rate Limits](https://docs.anthropic.com/claude/reference/rate-limits)
- [Error Codes](https://docs.anthropic.com/claude/reference/errors)
- [Status Page](https://status.anthropic.com)

## 相关 Runbooks

- [error-rate.md](error-rate.md)
- [high-latency.md](high-latency.md)

---

**版本**: 1.0
**最后更新**: 2026-01-03
