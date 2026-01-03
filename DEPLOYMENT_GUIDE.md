# Voice Agent - Deployment Guide

完整的部署和测试指南，用于启动 Voice Agent 及其可观测性栈。

## 前置要求

### 系统要求

- **操作系统**: Linux, macOS, 或 Windows (with WSL2)
- **内存**: 最小 8GB RAM (推荐 16GB)
- **磁盘**: 最小 20GB 可用空间
- **CPU**: 2+ cores

### 软件要求

1. **Docker** (20.10+)
   ```bash
   docker --version
   # 应显示: Docker version 20.10.x or higher
   ```

2. **Docker Compose** (1.29+ 或 Docker Compose V2)
   ```bash
   # V1
   docker-compose --version

   # V2
   docker compose version
   ```

3. **Git**
   ```bash
   git --version
   ```

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/chicogong/voice-agent.git
cd voice-agent
```

### 2. 配置环境变量

创建 `.env` 文件：

```bash
cp .env.example .env
```

编辑 `.env` 文件并设置必需的环境变量：

```bash
# 必需
ANTHROPIC_API_KEY=your_api_key_here

# 可观测性配置
TRACING_ENABLED=true
OTLP_ENDPOINT=http://tempo:4317
LOG_FORMAT=json
LOG_LEVEL=INFO
ENVIRONMENT=production

# Redis 配置
REDIS_ENABLED=true
REDIS_URL=redis://redis:6379/0
```

### 3. 启动可观测性栈

```bash
# 启动所有服务
docker-compose -f docker-compose.observability.yml up -d

# 查看服务状态
docker-compose -f docker-compose.observability.yml ps

# 查看日志
docker-compose -f docker-compose.observability.yml logs -f
```

### 4. 验证部署

访问以下服务确认部署成功：

| 服务 | URL | 凭据 | 状态检查 |
|------|-----|------|---------|
| Voice Agent API | http://localhost:8000 | - | http://localhost:8000/health |
| Swagger UI | http://localhost:8000/docs | - | API 文档 |
| Grafana | http://localhost:3000 | admin/admin | 仪表板 |
| Prometheus | http://localhost:9090 | - | http://localhost:9090/targets |
| Jaeger UI | http://localhost:16686 | - | 追踪可视化 |
| Kibana | http://localhost:5601 | - | 日志分析 |

## 详细部署步骤

### 选项 A: 完整可观测性栈（推荐）

包含所有监控、日志和追踪组件：

```bash
# 使用可观测性配置启动
docker-compose -f docker-compose.observability.yml up -d

# 等待所有服务启动（约 60-90 秒）
sleep 90

# 检查服务健康状态
docker-compose -f docker-compose.observability.yml ps
```

**包含的服务（12个）：**
- voice-agent (主应用)
- redis (会话存储)
- prometheus (指标收集)
- grafana (可视化)
- loki (日志聚合)
- promtail (日志收集)
- tempo (追踪存储)
- jaeger (追踪UI)
- elasticsearch (日志存储)
- logstash (日志处理)
- kibana (日志分析)
- redis-exporter (Redis 指标)

### 选项 B: 基础部署（仅应用）

如果只需要运行应用而不需要可观测性功能：

```bash
# 创建简化的 docker-compose.yml
cat > docker-compose.yml << 'EOF'
version: '3.8'

services:
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis-data:/data
    networks:
      - voice-agent-network

  voice-agent:
    build: .
    ports:
      - "8000:8000"
    environment:
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
      - HOST=0.0.0.0
      - PORT=8000
      - REDIS_ENABLED=true
      - REDIS_URL=redis://redis:6379/0
      - TRACING_ENABLED=false
    depends_on:
      - redis
    networks:
      - voice-agent-network

networks:
  voice-agent-network:
    driver: bridge

volumes:
  redis-data:
EOF

# 启动
docker-compose up -d
```

## 测试和验证

### 自动化测试

运行验证脚本确认配置正确：

```bash
# 运行配置验证测试
bash test_observability.sh
```

预期输出：
```
✓ docker-compose.observability.yml syntax
✓ Prometheus configuration syntax
✓ 12 services defined
✓ Dashboard with 9 panels
✅ All validations passed!
```

### 手动测试

#### 1. 健康检查

```bash
# API 健康检查
curl http://localhost:8000/health

# 预期输出
{
  "status": "healthy",
  "version": "2.1.0",
  "timestamp": "2024-01-03T...",
  "services": {
    "api": "healthy",
    "session_manager": "healthy",
    "llm": "healthy",
    "tts": "healthy"
  }
}
```

#### 2. 测试聊天功能

```bash
# 发送聊天请求
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hello, how are you?",
    "session_id": null
  }'

# 预期返回
{
  "response": "Hello! I'm doing well...",
  "session_id": "uuid-here",
  "message_count": 2
}
```

#### 3. 验证 Prometheus 指标

```bash
# 获取 Prometheus 格式指标
curl http://localhost:8000/metrics

# 应该看到类似输出
# HELP voice_agent_http_requests_total Total HTTP requests
# TYPE voice_agent_http_requests_total counter
voice_agent_http_requests_total{method="POST",endpoint="/chat",status="200"} 1.0
```

#### 4. 检查 Prometheus 抓取目标

访问 http://localhost:9090/targets

应该看到所有目标状态为 "UP"：
- voice-agent (8000)
- redis-exporter (9121)
- prometheus (9090)
- grafana (3000)
- loki (3100)
- tempo (3200)

#### 5. 验证追踪功能

1. 发送几个请求以生成追踪数据：
   ```bash
   for i in {1..5}; do
     curl -X POST http://localhost:8000/chat \
       -H "Content-Type: application/json" \
       -d "{\"message\": \"Test message $i\"}"
   done
   ```

2. 访问 Jaeger UI: http://localhost:16686
   - 选择服务: `voice-agent`
   - 点击 "Find Traces"
   - 应该看到追踪记录列表

3. 点击任意追踪查看详细的 span 信息

#### 6. 验证日志聚合

**Loki (推荐):**

1. 访问 Grafana: http://localhost:3000 (admin/admin)
2. 进入 Explore
3. 选择数据源: Loki
4. 查询示例：
   ```logql
   {service="voice-agent"}
   {service="voice-agent"} |= "ERROR"
   {service="voice-agent"} | json | level="INFO"
   ```

**Kibana (ELK Stack):**

1. 访问 Kibana: http://localhost:5601
2. 创建索引模式:
   - Management → Index Patterns → Create
   - 索引模式: `voice-agent-logs-*`
   - 时间字段: `timestamp`
3. 进入 Discover 查看日志

#### 7. 验证 Grafana 仪表板

1. 访问 Grafana: http://localhost:3000
2. 登录 (admin/admin)
3. 导航: Dashboards → Browse → Voice Agent
4. 打开 "Voice Agent - Overview"
5. 应该看到 9 个面板显示实时指标

## 常见问题排查

### 问题 1: 服务无法启动

**症状**: `docker-compose ps` 显示服务状态为 "Exit" 或 "Restarting"

**解决方案**:
```bash
# 查看服务日志
docker-compose -f docker-compose.observability.yml logs <service-name>

# 常见原因:
# 1. 内存不足 - 增加 Docker 可用内存
# 2. 端口冲突 - 检查端口占用: lsof -i :8000
# 3. 环境变量缺失 - 检查 .env 文件
```

### 问题 2: Grafana 数据源连接失败

**症状**: Grafana 显示 "Data source is not working"

**解决方案**:
```bash
# 从 Grafana 容器内测试连接
docker exec -it voice-agent-grafana sh
ping prometheus
ping loki
ping tempo

# 如果 ping 失败，检查网络配置
docker network inspect voice-agent-network
```

### 问题 3: Prometheus 抓取目标显示 DOWN

**症状**: Prometheus targets 页面显示目标状态为 DOWN

**解决方案**:
```bash
# 检查目标服务是否运行
docker-compose ps voice-agent

# 检查服务日志
docker-compose logs voice-agent

# 验证 metrics 端点
curl http://localhost:8000/metrics
```

### 问题 4: 追踪数据未显示

**症状**: Jaeger UI 中没有追踪记录

**解决方案**:
1. 确认 `.env` 中 `TRACING_ENABLED=true`
2. 检查 Tempo 服务运行状态:
   ```bash
   docker-compose logs tempo
   ```
3. 验证应用日志中有追踪初始化信息:
   ```bash
   docker-compose logs voice-agent | grep -i trace
   ```

### 问题 5: 日志未出现在 Loki

**症状**: Grafana Loki 查询无结果

**解决方案**:
1. 确认 `LOG_FORMAT=json` 在 `.env` 中
2. 检查 Promtail 状态:
   ```bash
   docker-compose logs promtail
   ```
3. 验证 Docker 日志标签:
   ```bash
   docker inspect voice-agent | grep -A 10 Labels
   ```

## 性能优化

### 生产环境建议

1. **调整采样率**（降低追踪开销）:
   ```bash
   # .env
   TRACE_SAMPLE_RATE=0.05  # 5% 采样
   ```

2. **增加工作进程数**:
   ```yaml
   # docker-compose.observability.yml
   voice-agent:
     environment:
       - WORKERS=4  # 根据 CPU 核心数调整
   ```

3. **配置资源限制**:
   ```yaml
   voice-agent:
     deploy:
       resources:
         limits:
           cpus: '2'
           memory: 2G
         reservations:
           memory: 1G
   ```

4. **启用数据持久化**:
   ```yaml
   volumes:
     prometheus-data:
       driver: local
       driver_opts:
         type: none
         o: bind
         device: /data/prometheus
   ```

## 备份和恢复

### 备份数据

```bash
# 备份 Prometheus 数据
docker run --rm -v voice-agent_prometheus-data:/data \
  -v $(pwd)/backup:/backup alpine \
  tar czf /backup/prometheus-$(date +%Y%m%d).tar.gz -C /data .

# 备份 Grafana 仪表板
docker exec voice-agent-grafana \
  grafana-cli admin export-dashboards /tmp/dashboards
docker cp voice-agent-grafana:/tmp/dashboards ./backup/

# 备份 Elasticsearch 索引（如使用 ELK）
docker exec voice-agent-elasticsearch \
  curl -X PUT "localhost:9200/_snapshot/my_backup/snapshot_$(date +%Y%m%d)"
```

### 恢复数据

```bash
# 恢复 Prometheus 数据
docker run --rm -v voice-agent_prometheus-data:/data \
  -v $(pwd)/backup:/backup alpine \
  tar xzf /backup/prometheus-20240103.tar.gz -C /data

# 重启服务应用更改
docker-compose -f docker-compose.observability.yml restart prometheus
```

## 扩展和定制

### 添加自定义仪表板

1. 在 Grafana UI 中创建仪表板
2. 导出 JSON:
   ```bash
   curl -u admin:admin \
     http://localhost:3000/api/dashboards/uid/<dashboard-uid> \
     | jq '.dashboard' > grafana/dashboards/my-custom-dashboard.json
   ```
3. 重启 Grafana 使其生效

### 添加告警规则

编辑 `observability/prometheus/alerts.yml`:

```yaml
groups:
  - name: voice_agent_alerts
    rules:
      - alert: HighErrorRate
        expr: rate(voice_agent_errors_total[5m]) > 0.1
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "High error rate: {{ $value }}"
```

更新 Prometheus 配置并重启。

## 监控最佳实践

1. **设置告警**: 配置关键指标的告警通知
2. **定期审查仪表板**: 每周检查性能趋势
3. **追踪关键路径**: 监控 P95/P99 延迟
4. **日志保留策略**: 根据合规要求调整
5. **定期备份**: 自动化备份关键数据

## 停止和清理

### 停止服务

```bash
# 停止所有服务
docker-compose -f docker-compose.observability.yml down

# 停止并删除数据卷
docker-compose -f docker-compose.observability.yml down -v
```

### 清理资源

```bash
# 删除未使用的镜像
docker image prune -a

# 清理系统
docker system prune -a --volumes
```

## 下一步

- 阅读 [OBSERVABILITY.md](OBSERVABILITY.md) 了解详细的可观测性功能
- 查看 [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md) 了解高级功能
- 访问 [API 文档](http://localhost:8000/docs) 探索所有端点

## 获取帮助

遇到问题？

1. 查看服务日志: `docker-compose logs <service-name>`
2. 检查健康状态: `curl http://localhost:8000/health`
3. 验证配置: `bash test_observability.sh`
4. 提交 Issue: https://github.com/chicogong/voice-agent/issues
