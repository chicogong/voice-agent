# Runbook: VoiceAgentRedisDown

Redis 服务宕机告警处理手册

## 告警信息

| 字段 | 值 |
|------|-----|
| **告警名称** | VoiceAgentRedisDown |
| **严重程度** | Critical |
| **触发条件** | `up{job="redis"} == 0` |
| **持续时间** | 1 分钟 |
| **影响范围** | 会话管理失败，无法保持对话上下文 |
| **预计恢复时间** | 5-15 分钟 |

## 告警含义

Redis 服务不可用，导致：
- 会话数据丢失
- 无法保存对话历史
- 新用户无法创建会话
- 应用可能降级为无状态模式

## 快速检查（30 秒）

```bash
# 1. 检查 Redis 容器状态
docker-compose ps redis

# 2. 测试 Redis 连接
docker exec voice-agent-redis redis-cli ping
# 预期: PONG

# 3. 查看 Redis 日志
docker-compose logs --tail=30 redis
```

## 诊断步骤

### 步骤 1: 确认 Redis 状态

```bash
# 容器状态
docker ps -a | grep redis

# 检查退出代码
docker inspect voice-agent-redis | jq '.[0].State'

# 查看 Redis 指标
docker exec voice-agent-redis redis-cli INFO | grep -E "used_memory|connected_clients|uptime_in_seconds"
```

### 步骤 2: 检查 Redis 日志

```bash
# 完整日志
docker-compose logs redis > /tmp/redis-crash-$(date +%Y%m%d-%H%M%S).log

# 查找错误
docker-compose logs redis | grep -i "error\|fatal\|warning" | tail -20

# 常见错误：
# - "Out of memory"
# - "Can't save in background"
# - "Disk full"
# - "Corrupted RDB"
```

### 步骤 3: 检查资源

```bash
# 内存使用
docker stats --no-stream voice-agent-redis

# 磁盘空间
df -h

# Redis 数据目录
docker exec voice-agent-redis ls -lh /data/
```

## 处理步骤

### 场景 A: Redis 容器崩溃

```bash
# 1. 尝试重启
docker-compose restart redis

# 2. 等待启动
sleep 5

# 3. 验证
docker exec voice-agent-redis redis-cli ping

# 4. 如果失败，查看日志
docker-compose logs redis --tail=50

# 5. 强制重建（数据会丢失！）
docker-compose stop redis
docker-compose rm -f redis
docker-compose up -d redis
```

### 场景 B: 内存不足 (OOM)

```bash
# 1. 确认是内存问题
docker-compose logs redis | grep -i "out of memory"

# 2. 临时增加内存限制
# 编辑 docker-compose.yml
#   redis:
#     command: redis-server --maxmemory 1gb

# 3. 重启 Redis
docker-compose restart redis

# 4. 清理过期数据
docker exec voice-agent-redis redis-cli
> FLUSHDB  # 清空当前数据库（谨慎！）
> exit

# 5. 长期方案：启用淘汰策略
# docker-compose.yml 中已配置:
# --maxmemory-policy allkeys-lru
```

### 场景 C: RDB 持久化失败

```bash
# 1. 检查磁盘空间
df -h

# 2. 如果磁盘满，清理空间
docker system prune -f
docker volume prune -f

# 3. 检查 RDB 文件
docker exec voice-agent-redis ls -lh /data/

# 4. 如果 RDB 损坏，移除并重启
docker exec voice-agent-redis mv /data/dump.rdb /data/dump.rdb.backup
docker-compose restart redis

# 5. 禁用持久化（临时）
docker-compose stop redis
docker-compose run --rm redis redis-server --save ""
```

### 场景 D: AOF 文件损坏

```bash
# 1. 检查 AOF 文件
docker exec voice-agent-redis redis-check-aof /data/appendonly.aof

# 2. 修复 AOF
docker exec voice-agent-redis redis-check-aof --fix /data/appendonly.aof

# 3. 重启 Redis
docker-compose restart redis

# 4. 验证数据
docker exec voice-agent-redis redis-cli
> DBSIZE
> KEYS *
```

### 场景 E: 网络问题

```bash
# 1. 检查网络连接
docker network inspect voice-agent-network

# 2. 测试从应用连接 Redis
docker exec voice-agent ping redis
docker exec voice-agent telnet redis 6379

# 3. 重启网络
docker-compose down
docker-compose up -d

# 4. 验证连接
docker exec voice-agent python -c "
import redis
r = redis.Redis(host='redis', port=6379, db=0)
print(r.ping())
"
```

## 验证修复

```bash
# 1. Redis 可用性
docker exec voice-agent-redis redis-cli ping
# 输出: PONG

# 2. 写入测试
docker exec voice-agent-redis redis-cli SET test "hello"
docker exec voice-agent-redis redis-cli GET test
# 输出: "hello"

# 3. 应用连接
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "test"}'
# 应返回 session_id

# 4. 检查指标
curl http://localhost:9090/api/v1/query?query=up{job=\"redis\"}
# value 应为: 1

# 5. 告警解除
# http://localhost:9093
# VoiceAgentRedisDown 应为: Resolved
```

## 数据恢复

如果 Redis 数据丢失：

```bash
# 1. 检查备份
ls -lh /var/lib/docker/volumes/voice-agent_redis-data/_data/

# 2. 从备份恢复（如果有）
docker-compose stop redis
# 复制备份文件到数据目录
cp /backup/dump.rdb /var/lib/docker/volumes/voice-agent_redis-data/_data/
docker-compose start redis

# 3. 验证数据
docker exec voice-agent-redis redis-cli DBSIZE

# 注意：会话数据通常可以重新创建，影响有限
```

## 预防措施

### 立即实施

1. **配置持久化策略**:
   ```yaml
   redis:
     command: >
       redis-server
       --appendonly yes
       --save 900 1
       --save 300 10
       --save 60 10000
   ```

2. **设置内存限制**:
   ```yaml
   redis:
     deploy:
       resources:
         limits:
           memory: 1G
   ```

3. **配置监控**:
   ```yaml
   # 确保 redis-exporter 运行
   docker-compose ps redis-exporter
   ```

### 本周内

1. **实施备份**:
   ```bash
   # 每日备份脚本
   #!/bin/bash
   docker exec voice-agent-redis redis-cli BGSAVE
   sleep 10
   docker cp voice-agent-redis:/data/dump.rdb \
     /backup/redis-$(date +%Y%m%d).rdb
   ```

2. **设置告警**:
   ```yaml
   # Prometheus alerts
   - alert: RedisMemoryHigh
     expr: redis_memory_used_bytes / redis_memory_max_bytes > 0.8
   ```

3. **文档化恢复流程**:
   - 备份位置
   - 恢复步骤
   - 联系人信息

### 本月内

1. **实施 Redis 集群**（高可用）:
   ```yaml
   # Redis Sentinel 或 Redis Cluster
   ```

2. **自动故障转移**:
   ```yaml
   # 配置副本
   redis-replica:
     image: redis:7-alpine
     command: redis-server --slaveof redis 6379
   ```

3. **定期演练**:
   - 模拟 Redis 故障
   - 验证恢复流程
   - 更新 Runbook

## 相关资源

- [Redis Documentation](https://redis.io/documentation)
- [Redis Persistence](https://redis.io/topics/persistence)
- [Redis Administration](https://redis.io/topics/admin)

## 相关 Runbooks

- [service-down.md](service-down.md)
- [high-sessions.md](high-sessions.md)

---

**版本**: 1.0
**最后更新**: 2026-01-03
