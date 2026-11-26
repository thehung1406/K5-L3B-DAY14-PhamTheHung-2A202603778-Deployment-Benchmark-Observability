# Deployment Information

## Public URL
https://k5-l3b-day14-phamthehung-2a202603778-deployment-production.up.railway.app

## Platform
Railway (Root Directory: `06-lab-complete`, Dockerfile multi-stage + Railway Redis)

## Test Commands

Đặt `BASE` và `AGENT_API_KEY` (biến môi trường đã cấu hình trên Railway), sau đó chạy 4 lệnh kiểm tra:

```bash
BASE="https://k5-l3b-day14-phamthehung-2a202603778-deployment-production.up.railway.app"
AGENT_API_KEY="YOUR_KEY"

# 1. Health check -> 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"

# 2. Readiness check (kiểm tra kết nối Redis trên Railway) -> 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"

# 3. POST /ask không có API key -> 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Hello"}'

# 4. POST /ask có API key hợp lệ -> 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
```

## Environment Variables Set (trên Railway Dashboard, không commit vào Git)
- `PORT` (Railway inject / target port `8000`)
- `REDIS_URL` (`${{Redis.REDIS_URL}}` — trỏ tới Railway Redis service)
- `AGENT_API_KEY` (secret đặt trên Railway Variables)
- `ENVIRONMENT` (`production`)
- `LOG_LEVEL` (`INFO`)
- `RATE_LIMIT_PER_MINUTE` (`10`)
- `DAILY_BUDGET_USD` (`1.0`)
- `MONTHLY_BUDGET_USD` (`10.0`)

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
