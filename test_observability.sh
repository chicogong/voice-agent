#!/bin/bash

# Voice Agent Observability Stack Test Script
# This script validates and tests the observability stack deployment

set -e

echo "========================================="
echo "Voice Agent Observability Stack Test"
echo "========================================="
echo ""

# Color codes
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Test counter
PASSED=0
FAILED=0

# Helper function to print test results
test_result() {
    if [ $1 -eq 0 ]; then
        echo -e "${GREEN}✓${NC} $2"
        ((PASSED++))
    else
        echo -e "${RED}✗${NC} $2"
        ((FAILED++))
    fi
}

echo "1. Validating Configuration Files"
echo "-----------------------------------"

# Validate YAML syntax
python3 -c "import yaml; yaml.safe_load(open('docker-compose.observability.yml'))" 2>/dev/null
test_result $? "docker-compose.observability.yml syntax"

python3 -c "import yaml; yaml.safe_load(open('observability/prometheus/prometheus.yml'))" 2>/dev/null
test_result $? "Prometheus configuration syntax"

python3 -c "import yaml; yaml.safe_load(open('observability/loki/loki-config.yml'))" 2>/dev/null
test_result $? "Loki configuration syntax"

python3 -c "import yaml; yaml.safe_load(open('observability/promtail/promtail-config.yml'))" 2>/dev/null
test_result $? "Promtail configuration syntax"

python3 -c "import yaml; yaml.safe_load(open('observability/tempo/tempo.yml'))" 2>/dev/null
test_result $? "Tempo configuration syntax"

python3 -c "import yaml; yaml.safe_load(open('grafana/provisioning/datasources/datasources.yml'))" 2>/dev/null
test_result $? "Grafana datasources configuration syntax"

python3 -c "import yaml; yaml.safe_load(open('grafana/provisioning/dashboards/dashboards.yml'))" 2>/dev/null
test_result $? "Grafana dashboards configuration syntax"

echo ""
echo "2. Validating Service Definitions"
echo "-----------------------------------"

# Check service count
SERVICE_COUNT=$(python3 -c "import yaml; data=yaml.safe_load(open('docker-compose.observability.yml')); print(len(data['services']))")
test_result $? "Docker Compose services defined (count: $SERVICE_COUNT)"

# Check required services
for service in voice-agent redis prometheus grafana loki promtail tempo jaeger elasticsearch logstash kibana redis-exporter; do
    python3 -c "import yaml; data=yaml.safe_load(open('docker-compose.observability.yml')); assert '$service' in data['services']" 2>/dev/null
    test_result $? "Service '$service' defined"
done

echo ""
echo "3. Validating Port Configurations"
echo "-----------------------------------"

# Check port mappings
declare -A expected_ports=(
    ["voice-agent"]="8000"
    ["redis"]="6379"
    ["prometheus"]="9090"
    ["grafana"]="3000"
    ["loki"]="3100"
    ["tempo"]="3200"
    ["jaeger"]="16686"
    ["elasticsearch"]="9200"
    ["kibana"]="5601"
)

for service in "${!expected_ports[@]}"; do
    port="${expected_ports[$service]}"
    python3 -c "
import yaml
data = yaml.safe_load(open('docker-compose.observability.yml'))
ports = data['services']['$service'].get('ports', [])
port_found = any('$port' in str(p) for p in ports)
assert port_found, 'Port $port not found'
" 2>/dev/null
    test_result $? "$service exposes port $port"
done

echo ""
echo "4. Validating File Structure"
echo "-----------------------------------"

# Check required files exist
required_files=(
    "backend/tracing.py"
    "backend/logging_config.py"
    "backend/main.py"
    "backend/config.py"
    "backend/requirements.txt"
    "Dockerfile"
    "OBSERVABILITY.md"
    "grafana/dashboards/voice-agent-overview.json"
)

for file in "${required_files[@]}"; do
    [ -f "$file" ]
    test_result $? "File exists: $file"
done

echo ""
echo "5. Validating Dependencies"
echo "-----------------------------------"

# Check OpenTelemetry dependencies in requirements.txt
grep -q "opentelemetry-api" backend/requirements.txt
test_result $? "opentelemetry-api in requirements.txt"

grep -q "opentelemetry-sdk" backend/requirements.txt
test_result $? "opentelemetry-sdk in requirements.txt"

grep -q "opentelemetry-instrumentation-fastapi" backend/requirements.txt
test_result $? "opentelemetry-instrumentation-fastapi in requirements.txt"

grep -q "opentelemetry-exporter-otlp" backend/requirements.txt
test_result $? "opentelemetry-exporter-otlp in requirements.txt"

grep -q "python-json-logger" backend/requirements.txt
test_result $? "python-json-logger in requirements.txt"

echo ""
echo "6. Validating Prometheus Scrape Targets"
echo "-----------------------------------"

# Check Prometheus targets
for target in voice-agent redis-exporter grafana loki tempo; do
    grep -q "$target" observability/prometheus/prometheus.yml
    test_result $? "Prometheus scrapes $target"
done

echo ""
echo "7. Validating Grafana Data Sources"
echo "-----------------------------------"

# Check Grafana datasources
for datasource in Prometheus Loki Jaeger Tempo; do
    grep -q "name: $datasource" grafana/provisioning/datasources/datasources.yml
    test_result $? "Grafana datasource: $datasource"
done

echo ""
echo "8. Validating Dashboard Panels"
echo "-----------------------------------"

# Check dashboard has expected panels
python3 -c "
import json
with open('grafana/dashboards/voice-agent-overview.json') as f:
    dashboard = json.load(f)
    panel_count = len(dashboard['dashboard']['panels'])
    print(f'Dashboard has {panel_count} panels')
    assert panel_count >= 9, 'Expected at least 9 panels'
" 2>/dev/null
test_result $? "Voice Agent dashboard has 9+ panels"

echo ""
echo "========================================="
echo "Test Summary"
echo "========================================="
echo -e "${GREEN}Passed: $PASSED${NC}"
echo -e "${RED}Failed: $FAILED${NC}"
echo ""

if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}✅ All tests passed! Observability stack is ready for deployment.${NC}"
    echo ""
    echo "To deploy the stack:"
    echo "  docker-compose -f docker-compose.observability.yml up -d"
    echo ""
    echo "Access the services at:"
    echo "  - Voice Agent:  http://localhost:8000"
    echo "  - Grafana:      http://localhost:3000 (admin/admin)"
    echo "  - Prometheus:   http://localhost:9090"
    echo "  - Jaeger:       http://localhost:16686"
    echo "  - Kibana:       http://localhost:5601"
    exit 0
else
    echo -e "${RED}❌ Some tests failed. Please review the errors above.${NC}"
    exit 1
fi
