# Runbook: VoiceAgentServiceDown

服务宕机告警处理手册

## 告警信息

| 字段 | 值 |
|------|-----|
| **告警名称** | VoiceAgentServiceDown |
| **严重程度** | Critical |
| **触发条件** | `up{job="voice-agent"} == 0` |
| **持续时间** | 1 分钟 |
| **影响范围** | 所有用户 - 完全不可用 |
| **预计恢复时间** | 5-15 分钟 |

## 告警含义

Prometheus 无法从 Voice Agent 应用抓取指标，意味着：

- 应用完全不可用
- 容器可能已停止或崩溃
- 网络或端口问题
- 健康检查失败导致容器重启

**这是最高优先级的告警 - 立即处理！**

## 快速检查（30 秒）

```bash
# 1. 检查容器状态
docker-compose ps voice-agent

# 2. 如果容器运行中，测试端口
curl -m 5 http://localhost:8000/health

# 3. 查看最近的日志
docker-compose logs --tail=50 voice-agent
```

**立即判断**:
- 容器状态: `Exit` → 容器崩溃，跳到"容器崩溃"场景
- 容器状态: `Up` 但无法访问 → 跳到"端口/网络问题"场景
- 容器不存在 → 跳到"容器丢失"场景

## 诊断步骤

### 步骤 1: 确认容器状态

```bash
# 详细状态
docker ps -a | grep voice-agent

# 查看退出代码（如果已停止）
docker inspect voice-agent | grep ExitCode

# 常见退出代码：
# 0   - 正常退出
# 1   - 应用错误
# 137 - 内存不足被杀
# 139 - Segmentation Fault
# 143 - SIGTERM（被终止）
```

### 步骤 2: 查看崩溃日志

```bash
# 查看完整日志
docker-compose logs voice-agent > /tmp/voice-agent-crash-$(date +%Y%m%d-%H%M%S).log

# 查找崩溃原因
docker-compose logs voice-agent | grep -i "error\|fatal\|exception\|killed" | tail -50

# 查看系统日志
journalctl -u docker.service --since "10 minutes ago" | grep voice-agent
```

### 步骤 3: 检查资源使用

```bash
# Docker 系统资源
docker system df

# 主机资源
free -h
df -h
top -bn1 | head -20

# 检查是否因资源不足被杀
dmesg | grep -i "out of memory\|oom"
```

## 处理步骤

### 场景 A: 容器崩溃（Exit Code 1）

**症状**:
- 容器状态为 `Exit 1`
- 日志显示应用错误/异常
- 启动失败

**解决方案**:

```bash
# 1. 查看详细错误
docker-compose logs voice-agent | tail -100

# 2. 常见启动错误：

# 2a. 缺少环境变量
if docker-compose logs voice-agent | grep -i "ANTHROPIC_API_KEY"; then
    echo "Missing API key!"
    # 检查 .env 文件
    cat .env | grep ANTHROPIC_API_KEY
    # 如果缺失，添加
    echo "ANTHROPIC_API_KEY=your-key-here" >> .env
fi

# 2b. 端口被占用
if docker-compose logs voice-agent | grep -i "address already in use"; then
    echo "Port 8000 in use!"
    # 查找占用进程
    lsof -i :8000
    # 或者修改端口
    # 编辑 docker-compose.yml，改为 8001:8000
fi

# 2c. 依赖服务未就绪
# 确保 Redis 先启动
docker-compose up -d redis
sleep 10
docker-compose up -d voice-agent

# 3. 重启容器
docker-compose restart voice-agent

# 4. 如果仍失败，查看构建日志
docker-compose build --no-cache voice-agent
docker-compose up -d voice-agent
```

### 场景 B: OOM (Out of Memory) - Exit Code 137

**症状**:
- Exit Code 137
- 日志显示 `Killed`
- dmesg 显示 OOM

**解决方案**:

```bash
# 1. 确认是 OOM
dmesg | grep -i "oom.*voice-agent"

# 2. 增加内存限制
cat >> docker-compose.yml << 'EOF'

  voice-agent:
    deploy:
      resources:
        limits:
          memory: 4G
        reservations:
          memory: 2G
EOF

# 3. 清理系统内存
sync && echo 3 | sudo tee /proc/sys/vm/drop_caches

# 4. 重启容器
docker-compose up -d voice-agent

# 5. 监控内存使用
watch -n 5 "docker stats --no-stream voice-agent"
```

### 场景 C: 容器健康检查失败

**症状**:
- 容器频繁重启
- 日志显示 `unhealthy`
- 健康检查失败

**解决方案**:

```bash
# 1. 检查健康检查配置
docker inspect voice-agent | jq '.[0].State.Health'

# 2. 手动测试健康检查
docker exec voice-agent curl -f http://localhost:8000/health

# 3. 临时禁用健康检查（调试用）
# 编辑 Dockerfile，注释掉 HEALTHCHECK
# 重新构建
docker-compose build voice-agent
docker-compose up -d voice-agent

# 4. 修复健康检查端点
# 检查应用代码中的 /health 实现

# 5. 增加健康检查容忍度
# docker-compose.yml
#   healthcheck:
#     interval: 60s
#     timeout: 30s
#     retries: 5
```

### 场景 D: 依赖服务不可用

**症状**:
- 日志显示连接失败
- Redis/LLM 连接错误
- 启动时卡住

**解决方案**:

```bash
# 1. 检查所有依赖服务
docker-compose ps

# 2. 启动依赖服务
docker-compose up -d redis

# 3. 等待服务就绪
for i in {1..30}; do
    docker exec voice-agent-redis redis-cli ping && break
    echo "Waiting for Redis..."
    sleep 2
done

# 4. 重启应用
docker-compose restart voice-agent

# 5. 如果 Redis 也有问题
# 参考: redis-down.md
```

### 场景 E: 配置错误

**症状**:
- 日志显示配置验证失败
- 环境变量错误
- 文件权限问题

**解决方案**:

```bash
# 1. 验证 .env 文件
cat .env

# 必需的环境变量：
# ANTHROPIC_API_KEY=...
# REDIS_URL=redis://redis:6379/0

# 2. 验证挂载卷
docker inspect voice-agent | jq '.[0].Mounts'

# 3. 检查文件权限
ls -la backend/
ls -la frontend/

# 4. 修复权限问题
chmod -R 755 backend/
chmod -R 755 frontend/

# 5. 重启容器
docker-compose restart voice-agent
```

### 场景 F: Docker 守护进程问题

**症状**:
- 所有容器都不响应
- Docker 命令超时
- Docker daemon 错误

**解决方案**:

```bash
# 1. 检查 Docker 守护进程状态
sudo systemctl status docker

# 2. 如果未运行，启动
sudo systemctl start docker

# 3. 查看 Docker 日志
sudo journalctl -u docker.service -n 100

# 4. 重启 Docker（谨慎！）
sudo systemctl restart docker

# 5. 重启所有容器
docker-compose up -d
```

## 紧急恢复

如果上述步骤都失败：

```bash
# 1. 完全停止服务
docker-compose down

# 2. 清理悬空资源
docker system prune -f

# 3. 从头开始
docker-compose up -d --build

# 4. 监控启动过程
docker-compose logs -f voice-agent

# 5. 如果仍失败，回滚代码
git log --oneline -10  # 查看最近提交
git checkout <last-stable-commit>
docker-compose up -d --build
```

## 验证修复

```bash
# 1. 确认容器运行
docker-compose ps voice-agent
# 状态应为: Up

# 2. 测试健康检查
curl http://localhost:8000/health
# 应返回 {"status":"healthy",...}

# 3. 测试核心功能
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "test"}'
# 应返回正常响应

# 4. 检查 Prometheus 抓取
curl http://localhost:9090/api/v1/targets | jq '.data.activeTargets[] | select(.job=="voice-agent")'
# health 应为: up

# 5. 确认告警解除
# 访问: http://localhost:9093
# VoiceAgentServiceDown 应变为 Resolved
```

## 预防措施

### 立即实施

1. **增加健康检查日志**:
   ```python
   @app.get("/health")
   async def health_check():
       logger.info("Health check called")
       # ... 详细检查
   ```

2. **配置自动重启**:
   ```yaml
   # docker-compose.yml
   voice-agent:
     restart: unless-stopped
   ```

3. **设置资源限制和预留**:
   ```yaml
   deploy:
     resources:
       limits:
         cpus: '2'
         memory: 4G
       reservations:
         memory: 2G
   ```

### 本周内

1. **实施优雅关闭**:
   ```python
   # main.py
   @app.on_event("shutdown")
   async def shutdown_event():
       logger.info("Shutting down gracefully...")
       await cleanup_resources()
   ```

2. **添加启动探针**:
   ```yaml
   healthcheck:
     test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
     start_period: 60s  # 给应用足够启动时间
   ```

3. **配置日志旋转**:
   ```yaml
   logging:
     driver: "json-file"
     options:
       max-size: "100m"
       max-file: "10"
   ```

### 本月内

1. **实施高可用**:
   ```bash
   # 多实例部署
   docker-compose up -d --scale voice-agent=3
   ```

2. **配置负载均衡**:
   ```yaml
   # 添加 nginx 或 traefik
   ```

3. **自动化监控和恢复**:
   ```bash
   # 监控脚本
   while true; do
       if ! curl -f http://localhost:8000/health; then
           docker-compose restart voice-agent
           notify_team "Auto-restarted voice-agent"
       fi
       sleep 60
   done
   ```

## 升级路径

### 5 分钟内未恢复

升级到: 架构师/系统管理员

提供:
- `docker-compose logs voice-agent` 完整输出
- `docker ps -a` 输出
- 系统资源状态
- 最近的部署/配置变更

### 15 分钟内未恢复

启动灾难恢复计划:
1. 通知所有利益相关方
2. 启用备份服务（如有）
3. 发布服务状态页面
4. 准备根因分析

## 相关 Runbooks

- [redis-down.md](redis-down.md) - Redis 宕机
- [error-rate.md](error-rate.md) - 高错误率
- [health-check-failing.md](health-check-failing.md) - 健康检查失败

---

**版本**: 1.0
**最后更新**: 2026-01-03
