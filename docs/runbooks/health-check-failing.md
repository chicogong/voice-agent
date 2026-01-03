# Runbook: VoiceAgentHealthCheckFailing

健康检查失败告警处理手册

## 告警信息

| 字段 | 值 |
|------|-----|
| **告警名称** | VoiceAgentHealthCheckFailing |
| **严重程度** | Critical |
| **触发条件** | `up{job="voice-agent"} == 0` |
| **持续时间** | 2 分钟 |
| **影响范围** | 服务可能不可用或严重降级 |
| **预计恢复时间** | 5-15 分钟 |

## 告警含义

健康检查端点 `/health` 不可达或返回失败状态，可能原因：
- 应用完全宕机
- 健康检查端点故障
- 依赖服务不可用
- 负载过高导致超时

## 快速检查（30 秒）

```bash
# 1. 直接测试健康检查
curl -v http://localhost:8000/health

# 2. 检查容器状态
docker-compose ps voice-agent

# 3. 查看最近日志
docker-compose logs --tail=30 voice-agent
```

**立即判断**:
- 如果容器不运行 → 参考 [service-down.md](service-down.md)
- 如果健康检查超时 → 继续本 Runbook
- 如果返回 unhealthy → 继续本 Runbook

## 诊断步骤

### 步骤 1: 分析健康检查响应

```bash
# 详细请求
curl -v -m 10 http://localhost:8000/health 2>&1

# 预期响应：
# {
#   "status": "healthy",
#   "version": "2.1.0",
#   "services": {
#     "api": "healthy",
#     "session_manager": "healthy",
#     "llm": "healthy",
#     "tts": "healthy"
#   }
# }

# 如果某个服务 unhealthy，记录下来
```

### 步骤 2: 检查依赖服务

```bash
# Redis
docker exec voice-agent-redis redis-cli ping

# LLM API（从容器内测试）
docker exec voice-agent python -c "
import os
from anthropic import Anthropic
client = Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))
try:
    client.messages.create(
        model='claude-3-5-sonnet-20241022',
        max_tokens=10,
        messages=[{'role': 'user', 'content': 'test'}]
    )
    print('LLM: OK')
except Exception as e:
    print(f'LLM: FAIL - {e}')
"
```

### 步骤 3: 检查应用负载

```bash
# 资源使用
docker stats --no-stream voice-agent

# 进程状态
docker exec voice-agent ps aux

# 网络连接
docker exec voice-agent netstat -an | grep ESTABLISHED | wc -l
```

## 处理步骤

### 场景 A: 健康检查超时

**症状**:
- curl 请求超时（>10秒）
- 日志无错误，但响应慢
- CPU 使用率高

**解决方案**:

```bash
# 1. 检查是否有阻塞操作
docker exec voice-agent python -c "
import sys
sys.path.insert(0, '/app')
# 检查事件循环
"

# 2. 重启应用（快速恢复）
docker-compose restart voice-agent

# 3. 调查根因
# 查看慢查询日志
docker-compose logs voice-agent | grep "duration_ms" | \
  awk '{if ($NF > 1000) print}' | tail -20

# 4. 优化健康检查
# 如果检查过于复杂，简化
# backend/main.py
# @app.get("/health")
# async def health_check():
#     return {"status": "healthy"}  # 简化版本
```

### 场景 B: 依赖服务失败

**症状**:
- 健康检查返回 `{"status": "unhealthy"}`
- services 中某个为 "unhealthy"
- 日志显示依赖连接失败

**解决方案**:

```bash
# 1. 识别失败的依赖
curl http://localhost:8000/health | jq '.services'

# 2. 根据失败的服务处理：

# 如果是 Redis
if [ "$(curl -s http://localhost:8000/health | jq -r '.services.session_manager')" = "unhealthy" ]; then
    echo "Redis issue detected"
    # 参考: redis-down.md
    docker-compose restart redis
    sleep 10
    docker-compose restart voice-agent
fi

# 如果是 LLM
if [ "$(curl -s http://localhost:8000/health | jq -r '.services.llm')" = "unhealthy" ]; then
    echo "LLM issue detected"
    # 参考: llm-failures.md
    # 检查 API 密钥和网络
fi

# 3. 实施降级（如果依赖持续失败）
# 编辑 backend/main.py
# 允许部分功能在依赖失败时仍可用
```

### 场景 C: 健康检查端点故障

**症状**:
- 返回 404 或 500
- 其他端点工作正常
- 健康检查代码有 bug

**解决方案**:

```bash
# 1. 测试其他端点
curl http://localhost:8000/
curl http://localhost:8000/docs

# 2. 如果其他端点正常
# 临时禁用健康检查（Docker）
# 编辑 Dockerfile，注释 HEALTHCHECK
# docker-compose build voice-agent
# docker-compose up -d voice-agent

# 3. 修复健康检查代码
# 查看错误
docker-compose logs voice-agent | grep "/health"

# 4. 常见问题：
# - 缺少依赖导入
# - 异步函数未正确await
# - 异常未捕获

# 5. 重新部署修复
git diff backend/main.py  # 检查修改
docker-compose restart voice-agent
```

### 场景 D: 内存泄漏/资源耗尽

**症状**:
- 内存使用持续增长
- 容器频繁重启
- OOM 错误

**解决方案**:

```bash
# 1. 检查内存使用趋势
docker stats --no-stream voice-agent

# 2. 查看内存泄漏迹象
docker exec voice-agent python -c "
import gc
import sys
gc.collect()
print(f'Objects: {len(gc.get_objects())}')
print(f'Memory (MB): {sys.getsizeof(gc.get_objects()) / 1024 / 1024}')
"

# 3. 临时增加内存
# docker-compose.yml
#   deploy:
#     resources:
#       limits:
#         memory: 4G

# 4. 重启应用释放内存
docker-compose restart voice-agent

# 5. 长期方案：
# - 使用内存分析工具 (memory_profiler)
# - 实施定期重启策略
# - 优化代码，避免大对象缓存
```

## 验证修复

```bash
# 1. 健康检查恢复
for i in {1..10}; do
    status=$(curl -s -m 5 http://localhost:8000/health | jq -r '.status')
    echo "[$i/10] Health status: $status"
    [ "$status" = "healthy" ] || echo "FAIL"
    sleep 2
done

# 2. 所有依赖健康
curl -s http://localhost:8000/health | jq '.services'
# 所有应为: "healthy"

# 3. Prometheus 能抓取
curl -s 'http://localhost:9090/api/v1/query?query=up{job="voice-agent"}' | \
  jq -r '.data.result[0].value[1]'
# 应为: 1

# 4. 测试核心功能
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "test"}'
# 应返回成功响应

# 5. 告警解除
# http://localhost:9093
# VoiceAgentHealthCheckFailing 应为 Resolved
```

## 预防措施

### 立即实施

1. **改进健康检查**:
   ```python
   @app.get("/health")
   async def health_check():
       try:
           # 快速检查，避免超时
           redis_ok = await check_redis_quick()

           return {
               "status": "healthy" if redis_ok else "degraded",
               "services": {
                   "api": "healthy",
                   "redis": "healthy" if redis_ok else "unhealthy"
               },
               "timestamp": datetime.utcnow()
           }
       except Exception as e:
           logger.error(f"Health check failed: {e}")
           return {
               "status": "unhealthy",
               "error": str(e)
           }, 503
   ```

2. **添加详细日志**:
   ```python
   logger.info("Health check called", extra={
       "response_time": time.time() - start_time
   })
   ```

3. **配置合理超时**:
   ```yaml
   # Dockerfile
   HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
     CMD curl -f http://localhost:8000/health || exit 1
   ```

### 本周内

1. **实施分层健康检查**:
   ```python
   @app.get("/health/liveness")  # 简单存活检查
   async def liveness():
       return {"status": "alive"}

   @app.get("/health/readiness")  # 就绪检查
   async def readiness():
       # 检查所有依赖
       ...

   @app.get("/health")  # 完整健康检查
   async def health():
       # 详细状态
       ...
   ```

2. **监控健康检查延迟**:
   ```python
   health_check_duration = Histogram(
       'health_check_duration_seconds',
       'Health check duration'
   )
   ```

3. **自动恢复机制**:
   ```yaml
   # docker-compose.yml
   healthcheck:
     test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
     interval: 30s
     timeout: 10s
     retries: 3
     start_period: 40s
   restart: unless-stopped
   ```

### 本月内

1. **实施优雅降级**:
   - 部分依赖失败时仍提供基础服务
   - 返回 `degraded` 状态而非 `unhealthy`

2. **定期健康测试**:
   ```bash
   # 每小时运行
   0 * * * * /usr/local/bin/health-check-test.sh
   ```

3. **建立 SLA**:
   - 健康检查可用性: 99.9%
   - 响应时间: < 1 秒
   - 自动告警

## 相关 Runbooks

- [service-down.md](service-down.md)
- [redis-down.md](redis-down.md)
- [llm-failures.md](llm-failures.md)
- [error-rate.md](error-rate.md)

---

**版本**: 1.0
**最后更新**: 2026-01-03
