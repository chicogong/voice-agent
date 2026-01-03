# Runbook: VoiceAgentHigh5xxRate

5xx 服务器错误率高告警处理手册

## 告警信息

| 字段 | 值 |
|------|-----|
| **告警名称** | VoiceAgentHigh5xxRate |
| **严重程度** | Critical |
| **触发条件** | `rate(voice_agent_http_requests_total{status=~"5.."}[5m]) > 0.02` |
| **持续时间** | 5 分钟 |
| **影响范围** | 服务器内部错误，用户请求失败 |
| **预计恢复时间** | 15-30 分钟 |

## 告警含义

服务器返回 5xx 错误的频率超过每秒 0.02 次（2%），表示：
- 应用内部错误
- 未捕获的异常
- 下游服务故障
- 资源耗尽

## 快速检查（30 秒）

```bash
# 1. 查看 5xx 错误分布
curl -s 'http://localhost:9090/api/v1/query?query=sum by(status)(rate(voice_agent_http_requests_total{status=~"5.."}[5m]))'

# 2. 查看最近错误日志
docker-compose logs voice-agent | grep " 5[0-9][0-9] " | tail -20

# 3. 检查受影响端点
docker-compose logs voice-agent | grep -oP '(POST|GET)\s+/\S+\s+5\d\d' | sort | uniq -c | sort -rn
```

## 诊断步骤

### 步骤 1: 识别错误类型

```bash
# 按状态码统计
docker-compose logs voice-agent | grep -oP ' 5\d\d ' | sort | uniq -c

# 常见 5xx 状态码：
# 500 - Internal Server Error（应用错误）
# 502 - Bad Gateway（上游服务错误）
# 503 - Service Unavailable（服务过载）
# 504 - Gateway Timeout（请求超时）
```

### 步骤 2: 查看错误堆栈

```bash
# 查找 Python 异常
docker-compose logs voice-agent | grep -B 2 -A 10 "Traceback"

# 导出完整日志
docker-compose logs voice-agent > /tmp/5xx-errors-$(date +%Y%m%d-%H%M%S).log

# 统计最常见的错误
grep "Error:" /tmp/5xx-errors-*.log | awk -F: '{print $NF}' | sort | uniq -c | sort -rn | head -10
```

### 步骤 3: 检查追踪数据

访问 Jaeger: http://localhost:16686

1. 筛选失败的追踪
2. 查看错误 span
3. 识别失败的服务调用

## 处理步骤

### 场景 A: 500 - 应用内部错误

**症状**:
- 日志显示 Python 异常
- 特定端点持续失败
- 错误堆栈指向代码问题

**解决方案**:

```bash
# 1. 识别最常见的异常
docker-compose logs voice-agent | grep "Traceback" -A 5 | grep "Error:" | sort | uniq -c | sort -rn

# 2. 常见异常处理：

# KeyError / AttributeError
# → 数据验证问题，检查输入验证

# ValueError / TypeError
# → 类型转换问题，检查数据类型

# ConnectionError / TimeoutError
# → 下游服务问题，参考其他 Runbook

# 3. 快速修复 - 添加异常处理
# 示例：
# try:
#     result = process_request(data)
# except Exception as e:
#     logger.error(f"Request failed: {e}", exc_info=True)
#     raise HTTPException(status_code=500, detail="Internal error")

# 4. 如果是新部署的代码问题
git log --oneline -5
git revert HEAD  # 回滚
docker-compose build voice-agent
docker-compose up -d voice-agent
```

### 场景 B: 502 - 上游服务错误

**症状**:
- 日志显示 Redis 或其他服务连接失败
- 间歇性 502 错误
- 上游服务不稳定

**解决方案**:

```bash
# 1. 检查 Redis 状态
docker-compose ps redis
docker exec voice-agent-redis redis-cli ping

# 2. 如果 Redis 有问题
# 参考: redis-down.md

# 3. 检查其他依赖
# LLM API 状态
curl -I https://api.anthropic.com

# 4. 实施重试逻辑（代码级别）
# 使用 tenacity 库添加重试

# 5. 临时禁用有问题的功能
# 编辑配置启用降级模式
```

### 场景 C: 503 - 服务过载

**症状**:
- 日志显示资源不足
- CPU/内存使用率高
- 请求队列积压

**解决方案**:

```bash
# 1. 检查资源使用
docker stats --no-stream voice-agent

# 2. 如果内存/CPU 高
# 临时扩容
docker-compose scale voice-agent=3

# 3. 增加资源限制
# 编辑 docker-compose.yml
#   deploy:
#     resources:
#       limits:
#         cpus: '4'
#         memory: 8G

# 4. 检查是否有慢查询
# 查看 Jaeger 追踪，找到慢请求

# 5. 启用限流保护
# 确保 RateLimitMiddleware 正常工作
curl http://localhost:8000/health
```

### 场景 D: 504 - 网关超时

**症状**:
- 日志显示请求超时
- LLM 请求时间过长
- 下游服务响应慢

**解决方案**:

```bash
# 1. 检查 LLM 延迟
curl -s 'http://localhost:9090/api/v1/query?query=histogram_quantile(0.95,rate(voice_agent_llm_request_duration_seconds_bucket[5m]))'

# 2. 如果 LLM 慢，参考: llm-failures.md

# 3. 增加超时配置
# backend/config.py
# request_timeout: int = 60  # 增加超时

# 4. 实施异步处理
# 对长时间任务使用后台任务

# 5. 优化慢查询
# 使用 Jaeger 追踪定位瓶颈
```

## 验证修复

```bash
# 1. 检查 5xx 错误率
watch -n 5 "curl -s 'http://localhost:9090/api/v1/query?query=rate(voice_agent_http_requests_total{status=~\"5..\"}[1m])' | jq -r '.data.result[0].value[1]'"

# 预期: < 0.001 (0.1%)

# 2. 测试各个端点
for endpoint in /health /chat /audio/synthesize; do
    echo "Testing $endpoint..."
    curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000$endpoint
done

# 预期: 所有返回 2xx 或 4xx (不是 5xx)

# 3. 查看 Grafana
# http://localhost:3000/d/voice-agent
# Error Rate 面板应显示下降

# 4. 确认告警解除
# http://localhost:9093
```

## 预防措施

### 立即实施

1. **改进错误处理**:
   ```python
   @app.exception_handler(Exception)
   async def global_exception_handler(request, exc):
       logger.error(f"Unhandled error: {exc}", exc_info=True)
       return JSONResponse(
           status_code=500,
           content={"error": "Internal server error"}
       )
   ```

2. **添加请求验证**:
   ```python
   from pydantic import BaseModel, validator

   class Request(BaseModel):
       message: str

       @validator('message')
       def validate_message(cls, v):
           if not v or len(v) > 10000:
               raise ValueError('Invalid message')
           return v
   ```

3. **实施熔断器**:
   ```python
   from circuitbreaker import circuit

   @circuit(failure_threshold=5)
   async def call_external_service():
       ...
   ```

### 本周内

1. **添加健康检查详情**:
   ```python
   @app.get("/health")
   async def health():
       return {
           "status": "healthy",
           "dependencies": {
               "redis": await check_redis(),
               "llm": await check_llm()
           }
       }
   ```

2. **实施请求追踪**:
   - 确保所有异常都被记录
   - 添加 request_id 到日志

3. **性能监控**:
   - 识别慢端点
   - 优化数据库查询
   - 缓存频繁请求

### 本月内

1. **实施全面测试**:
   ```bash
   # 集成测试
   pytest tests/integration/

   # 负载测试
   k6 run load-test.js
   ```

2. **建立错误预算**:
   - SLO: 99.9% 可用性
   - 错误预算: 0.1%
   - 自动告警超出预算

3. **混沌工程**:
   - 定期注入故障
   - 验证恢复机制
   - 改进容错能力

## 相关 Runbooks

- [error-rate.md](error-rate.md)
- [llm-failures.md](llm-failures.md)
- [redis-down.md](redis-down.md)

---

**版本**: 1.0
**最后更新**: 2026-01-03
