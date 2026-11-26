# Day 14 Lab — Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

1. **Hardcode secrets trong mã nguồn** (dòng 17–18): `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"` bị ghi cứng trong code — nếu push lên Git sẽ lộ thông tin nhạy cảm ngay lập tức.
2. **Không có quản lý cấu hình tập trung** (dòng 21–22): `DEBUG = True`, `MAX_TOKENS = 500` bị hardcode thay vì đọc từ biến môi trường, không thể đổi cấu hình theo từng môi trường (dev/staging/prod) mà không sửa code.
3. **Dùng `print()` thay cho structured logging và log ra secret** (dòng 33–38): dùng `print()` không có timestamp/level/JSON format nên khó tìm kiếm và gom log; nghiêm trọng hơn dòng 34 còn `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` làm lộ API key ra log.
4. **Không có health check / readiness endpoint** (dòng 42–43): thiếu `GET /health` và `GET /ready`, nên cloud platform hoặc load balancer không biết container còn sống hay đã sẵn sàng nhận traffic để tự restart hoặc điều phối.
5. **Bind `localhost`, cứng `port=8000` và bật `reload=True`** (dòng 49–54):
   - `host="localhost"` chỉ nhận kết nối nội bộ, không chạy được bên trong Docker/cloud (cần `0.0.0.0`).
   - `port=8000` cố định, không đọc từ biến `PORT` do nền tảng cloud (Railway/Render) cấp.
   - `reload=True` gây tốn tài nguyên và không an toàn trong production.
6. **Không xử lý graceful shutdown và không validate input chặt chẽ**: không có lifecycle/SIGTERM handler để chờ request đang chạy hoàn tất trước khi tắt tiến trình; endpoint `/ask` nhận `question` qua query string thay vì JSON body có kiểm tra lỗi rõ ràng.

---

### Exercise 1.2: Kết quả chạy bản `develop`

Lệnh gọi:
```bash
curl -sS -i -X POST "http://localhost:8000/ask?question=Hello"
```

Kết quả thực tế:
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:24:31 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

Nhận xét: App chạy được trên máy cá nhân, nhưng chưa sẵn sàng cho production vì lộ secret, không có health/readiness check, cứng host/port và không có graceful shutdown.

---

### Exercise 1.3: So sánh `develop` vs `production`

| Feature | Develop (`develop/app.py`) | Production (`production/app.py` + `config.py`) | Tại sao quan trọng? |
| :--- | :--- | :--- | :--- |
| **Config & Secrets** | Hardcode trực tiếp trong code (`OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG=True`, dòng 17–22) | Đọc từ biến môi trường qua `Settings` trong `config.py` (`os.getenv(...)`) và fail-fast nếu thiếu secret ở production | Tránh lộ secret lên Git, tuân thủ 12-Factor App, dễ đổi cấu hình giữa dev/staging/prod mà không cần sửa code |
| **Health & Readiness** | Không có | Có `GET /health` (liveness: uptime, version, env) và `GET /ready` (readiness: trả `503` khi chưa sẵn sàng, dòng 135–161) | Giúp orchestrator/cloud phát hiện container chết để restart và ngăn load balancer đẩy traffic vào instance chưa sẵn sàng |
| **Logging** | Dùng `print()` dạng text tự do và in cả `OPENAI_API_KEY` (dòng 33–38) | Dùng `logging` dạng structured JSON (`{"time":..., "level":..., "msg":...}`), chỉ log metadata như `question_length`, `client_ip`, không log secret (dòng 28–32, 111–122) | Dễ parse/tìm kiếm/tạo alert trên hệ thống gom log (Loki, Datadog, ELK) và đảm bảo an toàn dữ liệu nhạy cảm |
| **Shutdown** | Tắt đột ngột, không có `lifespan` hay signal handler | Có `@asynccontextmanager lifespan` (đặt `is_ready = False`, chờ request hoàn tất) và bắt `SIGTERM` (dòng 39–67, 180–189) | Tránh cắt ngang request đang xử lý khi deploy mới hoặc scale down (zero-downtime deployment) |
| **Network & Runtime** | `host="localhost"`, `port=8000`, `reload=True` (dòng 49–54) | `host=settings.host` (`0.0.0.0`), `port=settings.port` (từ `PORT`), `reload=settings.debug` (mặc định `False`, dòng 194–199) | Chạy được trong Docker và trên cloud platform, tối ưu hiệu năng và ổn định |
| **API Contract & CORS** | Nhận `question` qua query param, không có CORS middleware | Nhận JSON body `{"question": "..."}` với validation `422`, cấu hình `CORSMiddleware` (dòng 77–82, 102–128) | Chuẩn hóa giao tiếp REST API, kiểm soát nguồn gọi hợp lệ |

**Ví dụ cụ thể 1 anti-pattern đã được sửa (kèm dòng code):**
- Trong `01-localhost-vs-production/develop/app.py` dòng 49–54: `uvicorn.run("app:app", host="localhost", port=8000, reload=True)` bị gắn cứng `localhost`, `port=8000`, `reload=True`.
- Trong `01-localhost-vs-production/production/app.py` dòng 194–199 kết hợp `config.py` dòng 17–19: đã chuyển sang đọc `HOST` (mặc định `0.0.0.0`), `PORT` (mặc định `8000`), `DEBUG` (mặc định `false`).

**Kết quả test thực tế bản `production`:**
```http
# GET /health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":1.5,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:24:35.411465+00:00"}

# GET /ready
HTTP/1.1 200 OK
{"ready":true}

# POST /ask
HTTP/1.1 200 OK
{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","model":"gpt-4o-mini"}
```

---

## Part 2: Docker Containerization

### Exercise 2.1: Trả lời 4 câu hỏi về `02-docker/develop/Dockerfile`

1. **Base image là gì?**
   - `python:3.11` (bản đầy đủ gồm Python + nhiều công cụ hệ thống và compiler, dung lượng lớn ~1 GB+).
2. **Working directory là gì?**
   - `/app` (đặt bằng lệnh `WORKDIR /app`). Mọi lệnh `COPY`, `RUN`, `CMD` phía sau đều chạy tương đối trong `/app`.
3. **Tại sao `COPY requirements.txt` trước `COPY . .` (hay `COPY app.py`)?**
   - Để tận dụng **Docker layer cache**. `requirements.txt` ít thay đổi hơn mã nguồn (`app.py`). Khi đặt `COPY requirements.txt` và `RUN pip install` ở trên, mỗi lần chỉ sửa code ứng dụng, Docker sẽ dùng lại cache của layer cài thư viện thay vì tải và cài lại toàn bộ dependencies từ đầu → build nhanh hơn nhiều.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?**
   - `ENTRYPOINT` định nghĩa tiến trình chính cố định của container (khó bị ghi đè trừ khi dùng `--entrypoint`).
   - `CMD` cung cấp lệnh chạy mặc định (hoặc tham số mặc định cho `ENTRYPOINT`), và có thể dễ dàng bị ghi đè khi truyền tham số lúc `docker run <image> <command>`.

---

### Exercise 2.2: Build và chạy `my-agent:develop`

Lệnh build từ gốc repo:
```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -d --name p2-dev-test -p 8000:8000 my-agent:develop
curl -sS -i -X POST "http://localhost:8000/ask?question=What+is+Docker%3F"
```

Kết quả gọi container thực tế:
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:31:14 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

---

### Exercise 2.3: Multi-stage build & so sánh dung lượng image

Phân tích `02-docker/production/Dockerfile`:
- **Stage 1 (`builder`):** Dựa trên `python:3.11-slim`, cài công cụ build (`gcc`, `libpq-dev`), rồi chạy `pip install --no-cache-dir --user -r requirements.txt` vào `/root/.local`.
- **Stage 2 (`runtime`):** Tạo mới từ `python:3.11-slim`, tạo non-root user `appuser`, chỉ `COPY --from=builder /root/.local /home/appuser/.local`, copy `main.py` và `utils/mock_llm.py`, thiết lập `USER appuser`, thêm `HEALTHCHECK` và chạy `uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2`.
- **Tại sao image nhỏ hơn?** Vì Stage 2 dùng base `slim` (nhẹ hơn nhiều so với `python:3.11` full) và **bỏ lại toàn bộ công cụ biên dịch** (`gcc`, `libpq-dev`, apt cache) ở Stage 1, chỉ mang theo đúng các gói Python đã biên dịch sẵn sang runtime image.

Kết quả đo thực tế bằng `docker images`:
```text
REPOSITORY   TAG        SIZE
my-agent     advanced   240MB
my-agent     develop    1.67GB
```

- **Develop (`my-agent:develop`):** `1.67 GB` (~1670 MB)
- **Production (`my-agent:advanced`):** `240 MB`
- **Chênh lệch:** Giảm **~85.6%** (`(1670 - 240) / 1670 ≈ 85.6%`), nhỏ hơn rất nhiều so với ngưỡng `< 500 MB`.

---

### Exercise 2.4: Docker Compose Stack (`02-docker/production/`)

**Các service trong stack và cách giao tiếp:**
Stack gồm 4 service chạy chung trong Docker bridge network `internal`:
1. **`nginx`** (`nginx:alpine`): Reverse proxy & load balancer, là service duy nhất mở cổng ra ngoài (`80:80`, `443:443`), chuyển tiếp request vào `http://agent:8000`.
2. **`agent`** (build từ `02-docker/production/Dockerfile`, target `runtime`): FastAPI AI agent lắng nghe cổng `8000` nội bộ, chờ `redis` và `qdrant` ở trạng thái `service_healthy` mới khởi động.
3. **`redis`** (`redis:7-alpine`): Cache/rate-limit/session trên cổng nội bộ `6379`, lưu bền vững qua volume `redis_data`.
4. **`qdrant`** (`qdrant/qdrant:v1.9.0`): Vector database cho RAG trên cổng nội bộ `6333`, lưu bền vững qua volume `qdrant_data`.

**Sơ đồ kiến trúc:**
```text
Client (Browser / curl)
        │  HTTP :80 / HTTPS :443
        ▼
  ┌───────────┐
  │   nginx   │  (Reverse Proxy & Load Balancer)
  └─────┬─────┘
        │  internal network (:8000)
        ▼
  ┌───────────┐       :6379       ┌───────────┐
  │   agent   │ ────────────────► │   redis   │ ──► [volume: redis_data]
  │ (FastAPI) │                   └───────────┘
  └─────┬─────┘
        │             :6333       ┌───────────┐
        └───────────────────────► │  qdrant   │ ──► [volume: qdrant_data]
                                  └───────────┘
```

**Kết quả test thực tế qua Nginx (`docker compose -p k5-day14-docker up -d --build`):**
```http
# GET http://localhost/health
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"status":"ok","uptime_seconds":0.4,"version":"2.0.0","timestamp":"2026-11-26T07:32:19.754215"}

# POST http://localhost/ask
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

---

## Part 3: Cloud Deployment

### Exercise 3.1: Deploy Agent Part 6 lên Railway

- **Public URL:** https://k5-l3b-day14-phamthehung-2a202603778-deployment-production.up.railway.app
- **Chi tiết triển khai & lệnh kiểm tra:** xem [DEPLOYMENT.md](DEPLOYMENT.md)
- **Screenshots:** `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`

### So sánh `railway.toml` vs `render.yaml`

| Tiêu chí | `railway.toml` (Railway) | `render.yaml` (Render Blueprint) | Vì sao khác nhau? |
| :--- | :--- | :--- | :--- |
| **Định dạng & phạm vi** | TOML, cấu hình **cho 1 service** (`[build]`, `[deploy]`) | YAML, khai báo **IaC cho cả stack** (`services:` gồm nhiều web/worker/DB) | Railway thiên về cấu hình nhanh từng service trên UI/CLI; Render Blueprint quản lý toàn bộ hạ tầng bằng 1 file YAML |
| **Build & Runtime** | `builder = "DOCKERFILE"`, `dockerfilePath = "Dockerfile"` | `type: web`, `runtime: docker`, `dockerfilePath: ./Dockerfile` | Render cần khai báo rõ loại service (`web`, `worker`, `cron`) trong cùng 1 file |
| **Health check** | `healthcheckPath = "/health"`, `healthcheckTimeout = 100` | `healthCheckPath: /health` | Cả hai đều dùng để xác nhận container sống trước khi route traffic, chỉ khác tên key theo convention TOML/YAML |
| **Biến môi trường & Secrets** | Đặt trực tiếp trên Dashboard/CLI (`railway variables set`), tham chiếu DB bằng `${{Redis.REDIS_URL}}` | Khai báo ngay trong `envVars:`; secret dùng `generateValue: true` (tự sinh) hoặc `sync: false` (nhập tay trên dashboard) | Cả hai đều tránh hardcode secret vào Git; Render cho phép liệt kê schema biến môi trường ngay trong Blueprint |
| **Chính sách restart** | `restartPolicyType = "ON_FAILURE"`, `restartPolicyMaxRetries = 3` | Quản lý tự động bởi nền tảng Render | Railway cho phép tinh chỉnh số lần retry ngay trong `railway.toml` |

### Exercise 3.3: Google Cloud Run CI/CD Pipeline (`03-cloud-deployment/production-cloud-run/`)

Đọc `cloudbuild.yaml` và `service.yaml`, pipeline CI/CD tự động chạy khi push lên nhánh `main` gồm 4 bước tuần tự:
1. **Test (`test`):** Dùng `python:3.11-slim` cài `requirements.txt` và `pytest`, chạy `pytest tests/ -v --tb=short` — chỉ khi pass mới đi tiếp.
2. **Build (`build`):** Dùng `gcr.io/cloud-builders/docker` build Docker image với layer cache (`--cache-from ...:latest`) và gắn 2 tag (`:$COMMIT_SHA` và `:latest`).
3. **Push (`push`):** Đẩy toàn bộ các tag image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **Deploy (`deploy`):** Gọi `gcloud run deploy` triển khai image `:$COMMIT_SHA` lên Cloud Run (`asia-southeast1`, `min-instances=1` tránh cold start, `max-instances=10`, `512Mi` RAM, `1 CPU`, concurrency 80 trong `service.yaml`), cấu hình `livenessProbe` (`/health`), `startupProbe` (`/ready`) và inject secret từ Google Secret Manager (`--set-secrets` / `secretKeyRef`) thay vì hardcode.

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/app.py`)

- **API key được kiểm tra ở đâu?** Trong dependency `verify_api_key` (dòng 39–54), đọc header `X-API-Key` qua `APIKeyHeader(name="X-API-Key", auto_error=False)` và gắn vào endpoint `/ask` bằng `Depends(verify_api_key)` (dòng 70). Các endpoint `/`, `/health` để public.
- **Điều gì xảy ra nếu thiếu hoặc sai key?** Thiếu header `X-API-Key` trả về `401 Unauthorized`; truyền sai key trả về `403 Forbidden`.
- **Làm sao rotate key an toàn?** Lưu key trong biến môi trường (`AGENT_API_KEY`) hoặc secret manager; khi xoay vòng (zero-downtime rotation), hỗ trợ tạm thời danh sách key hợp lệ (`[new_key, old_key]`), cập nhật client sang key mới, rồi thu hồi key cũ.

**Kết quả test thực tế (`AGENT_API_KEY=secret-key-123 python3 app.py`):**

```http
# 1. Không có key → 401
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

# 2. Sai key → 403
HTTP/1.1 403 Forbidden
content-type: application/json

{"detail":"Invalid API key."}

# 3. Đúng key (X-API-Key: secret-key-123) → 200
HTTP/1.1 200 OK
content-type: application/json

{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

---

### Exercise 4.2 & 4.3: JWT Authentication & Rate Limiting (`04-api-gateway/production/`)

**Phân tích JWT (`auth.py`):**
- Client gửi `username`/`password` tới `POST /auth/token` → server xác thực và ký JWT bằng thuật toán `HS256` chứa `sub` (username), `role`, `iat`, `exp` (hết hạn sau 60 phút).
- Các request sau gửi `Authorization: Bearer <TOKEN>` → `verify_token()` kiểm tra chữ ký và hạn dùng (stateless, không cần query DB mỗi request).

**Phân tích Rate Limiter (`rate_limiter.py`):**
- **Thuật toán:** **Sliding Window Log/Counter** (dùng `deque` lưu timestamp của từng request cho mỗi `user_id`, loại bỏ các timestamp cũ hơn `now - window_seconds`).
- **Giới hạn:** `rate_limiter_user` = **10 requests/phút** (`window_seconds=60`); `rate_limiter_admin` = **100 requests/phút**.
- **Cách phân biệt/bypass cho admin:** Dựa vào trường `role` trích từ JWT payload — nếu `role == "admin"` thì dùng tier limit cao hơn (`rate_limiter_admin`) hoặc bỏ qua bước kiểm tra rate limit tùy chính sách.

**Kết quả test thực tế với tài khoản `student` / `demo123` (đã che token):**

```http
# Lấy token tại POST /auth/token -> nhận access_token (<REDACTED>, expires_in_minutes: 60)

# Gọi lần đầu với Authorization: Bearer <REDACTED> -> 200 OK
HTTP/1.1 200 OK
content-type: application/json
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block

{"question":"Explain JWT","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","usage":{"requests_remaining":9,"budget_remaining_usd":2.1e-05}}
```

Vòng lặp gọi tiếp 12 lần liên tiếp trong cùng cửa sổ 60 giây:
```text
Req #1  -> HTTP 200
Req #2  -> HTTP 200
Req #3  -> HTTP 200
Req #4  -> HTTP 200
Req #5  -> HTTP 200
Req #6  -> HTTP 200
Req #7  -> HTTP 200
Req #8  -> HTTP 200
Req #9  -> HTTP 200   (đủ 10/10 requests trong 60s)
Req #10 -> HTTP 429
Req #11 -> HTTP 429
Req #12 -> HTTP 429
```

Response chi tiết khi chạm ngưỡng `429`:
```http
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795678496
retry-after: 59
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

---

### Exercise 4.4: Cost Guard (`cost_guard.py`)

- **Cơ chế trong bản mẫu:** `CostGuard` theo dõi số `input_tokens`, `output_tokens` và quy đổi ra USD theo đơn giá model. Trước khi gọi LLM sẽ gọi `check_budget(user_id)`:
  - Vượt ngân sách toàn hệ thống (`global_daily_budget_usd = $10/ngày`) → trả `503 Service Unavailable`.
  - Vượt ngân sách cá nhân (`daily_budget_usd = $1/ngày`) → trả `402 Payment Required`.
  - Đạt ≥ 80% ngân sách → ghi `WARNING` log.
  - Sau khi LLM trả lời, gọi `record_usage()` để cộng dồn chi phí.
- **Cách triển khai chuẩn production với Redis (stateless, scale nhiều instance):**
  - Lưu chi phí tích lũy trên Redis theo key `budget:{user_id}:{YYYY-MM}` (hoặc theo ngày `{YYYY-MM-DD}`).
  - Trước khi gọi LLM: đọc `current = float(redis.get(key) or 0)`, nếu `current + estimated_cost > limit` thì chặn và trả `402`.
  - Sau khi gọi LLM: cập nhật atomic bằng `INCRBYFLOAT key actual_cost` và đặt `EXPIRE` (ví dụ 32 ngày cho budget tháng hoặc 2 ngày cho budget ngày) để tự reset.
- **Tại sao cần cả Rate Limit lẫn Cost Guard?**
  - **Rate Limit** bảo vệ **tốc độ/lưu lượng** (chống spam, DDoS, bảo vệ CPU/RAM).
  - **Cost Guard** bảo vệ **tiền/ngân sách LLM** — vì một user gửi ít request (không vượt rate limit) nhưng mỗi prompt rất dài hoặc dùng model đắt vẫn có thể làm đội chi phí vượt ngân sách.

---

## Part 5: Scaling & Reliability

### Exercise 5.1: Health Checks — Liveness (`/health`) vs Readiness (`/ready`)

- **`GET /health` (Liveness probe):** Kiểm tra tiến trình ứng dụng còn sống hay bị treo (deadlock). Nếu trả về khác `200` hoặc timeout → nền tảng (Railway/Render/K8s) sẽ **restart container**. Vì vậy `/health` phải luôn trả `200` khi process còn sống, kể cả khi Redis/DB tạm thời mất kết nối (tránh restart vòng lặp vô ích).
- **`GET /ready` (Readiness probe):** Kiểm tra instance đã sẵn sàng nhận traffic chưa (đã load xong model, chưa bước vào giai đoạn shutdown, kết nối được Redis/DB). Nếu trả về `503` → load balancer **tạm ngừng đẩy request mới** vào instance đó mà không kill container.

Kết quả test thực tế trên `05-scaling-reliability/develop/app.py`:
```http
# GET /health -> 200 OK
{"status":"ok","uptime_seconds":1.6,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:35:13.448975+00:00","checks":{"memory":{"status":"ok","note":"psutil not installed"}}}

# GET /ready -> 200 OK
{"ready":true,"in_flight_requests":1}
```

---

### Exercise 5.2: Graceful Shutdown

- Khi orchestrator muốn dừng container (deploy bản mới hoặc scale down), nó gửi tín hiệu **`SIGTERM`** (khác với `SIGKILL` không thể bắt).
- Trong `05-scaling-reliability/develop/app.py`:
  1. Middleware `track_requests` đếm số request đang xử lý (`_in_flight_requests`).
  2. Khi nhận `SIGTERM`, `uvicorn` (`timeout_graceful_shutdown=30`) ngừng nhận kết nối mới và kích hoạt phần shutdown của `lifespan`.
  3. `lifespan` đặt `_is_ready = False` (để `/ready` trả `503`), chờ `_in_flight_requests == 0` rồi mới thoát an toàn.

Log thực tế khi gửi `kill -TERM`:
```text
INFO:     Shutting down
INFO:     Waiting for application shutdown.
2026-11-26 07:35:13,629 INFO 🔄 Graceful shutdown initiated...
2026-11-26 07:35:13,629 INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
INFO:     Finished server process [2351]
2026-11-26 07:35:13,629 INFO Received signal 15 — uvicorn will handle graceful shutdown
```

---

### Exercise 5.3: Stateless Design

- **Vì sao state trong RAM bị hỏng khi scale nhiều instance?** Mỗi container/instance có vùng nhớ RAM tách biệt. Nếu lưu lịch sử hội thoại, rate limit hay budget trong dict Python ở RAM, request 1 đi vào `agent-1` còn request 2 đi vào `agent-2` sẽ không thấy dữ liệu trước đó; và khi container restart toàn bộ state bị mất.
- **Giải pháp:** Đẩy toàn bộ shared state (session history, rate limit counter, cost guard) ra ngoài vào **Redis**, giúp mọi instance đều **stateless** và thay thế được cho nhau.

---

### Exercise 5.4 & 5.5: Load Balancing (3 Instances) & Test Stateless

Chạy stack trong `05-scaling-reliability/production/`:
```bash
touch .env.local
docker compose -p k5-day14-scaling up -d --build --scale agent=3
python3 test_stateless.py
docker compose -p k5-day14-scaling down -v
```

Trạng thái stack (3 container `agent` healthy sau Nginx trên cổng `8080` + 1 `redis` healthy):
```text
NAME                       SERVICE   STATUS                    PORTS
k5-day14-scaling-agent-1   agent     Up 13 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-2   agent     Up 13 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-3   agent     Up 12 seconds (healthy)   8000/tcp
k5-day14-scaling-nginx-1   nginx     Up 12 seconds             0.0.0.0:8080->80/tcp
k5-day14-scaling-redis-1   redis     Up 24 seconds (healthy)   6379/tcp
```

Kết quả chạy thực tế `python3 test_stateless.py`:
```text
Session ID: f57e92a9-4cd9-43d5-9cf7-f15ac2fff5ee

Request 1: [instance-14e351] -> Q: What is Docker?
Request 2: [instance-971cc4] -> Q: Why do we need containers?
Request 3: [instance-14e351] -> Q: What is Kubernetes?
Request 4: [instance-d385fc] -> Q: How does load balancing work?
Request 5: [instance-971cc4] -> Q: What is Redis used for?

Total requests: 5
Instances used: {'instance-971cc4', 'instance-d385fc', 'instance-14e351'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

**Giải thích kết quả:** 5 câu hỏi liên tiếp trong cùng một `session_id` được Nginx phân phối đều tới cả 3 instance khác nhau (`instance-14e351`, `instance-971cc4`, `instance-d385fc`). Dù mỗi lượt hỏi rơi vào một container khác nhau, khi gọi `GET /chat/{session_id}/history`, hệ thống vẫn trả về đầy đủ 10 tin nhắn (5 user + 5 assistant) vì toàn bộ lịch sử được lưu tập trung trong Redis.

---

## Part 6: Final Project (`06-lab-complete/`) — Kết quả `check_production_ready.py`

Chạy trong Ubuntu WSL2 (có Docker):
```bash
cd 06-lab-complete
python3 check_production_ready.py
```

Kết quả thực tế (đạt **12/12 tiêu chí · 43/43 checks**, Docker image **69 MB**, `docker stop` exit code `0` trong **0.8s**):

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

---

## AI Log

- **CP0 & CP1:** Hỏi trợ lý AI kiểm tra môi trường WSL2/Docker, đọc và đối chiếu code `01-localhost-vs-production/develop/app.py` với `production/app.py`, chạy thử cả 2 server trên Ubuntu WSL2 và tổng hợp bảng so sánh vào `MISSION_ANSWERS.md`. Đã tự xác minh trực tiếp output HTTP từ lệnh `curl` chạy trên máy.
- **CP2:** Hỏi trợ lý AI phân tích `Dockerfile` và `docker-compose.yml` trong `02-docker/`, chạy build 2 image (`my-agent:develop` = 1.67 GB, `my-agent:advanced` = 240 MB) và chạy stack Compose qua Nginx để lấy số đo và output HTTP thực tế, sau đó dọn stack bằng `docker compose -p k5-day14-docker down -v`.
- **CP3 (Part 4):** Hỏi trợ lý AI phân tích `auth.py`, `rate_limiter.py`, `cost_guard.py` trong `04-api-gateway/`, chạy thử cả bản `develop` (API Key: 401/403/200) và bản `production` (JWT `student`/`demo123` + vòng lặp kích hoạt `429 Too Many Requests`), che token và ghi kết quả vào `MISSION_ANSWERS.md`.
- **CP4 (Part 5):** Hỏi trợ lý AI giải thích liveness vs readiness và stateless design, chạy kiểm tra `/health`, `/ready`, `SIGTERM` trên `05-scaling-reliability/develop/`, scale 3 instance với `-p k5-day14-scaling` và chạy `test_stateless.py` xác minh cả 3 instance cùng chia sẻ 10 tin nhắn qua Redis, sau đó dọn stack bằng `down -v`.
- **CP5 (Part 6):** Hỏi trợ lý AI gợi ý hoàn thiện các `TODO` trong `06-lab-complete/` (`app/config.py`, `redis_client.py`, `auth.py`, `rate_limiter.py`, `cost_guard.py`, `main.py`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `railway.toml`, `render.yaml`) theo đúng hợp đồng trong `06-lab-complete/README.md`, không sửa `check_production_ready.py`. Đã tự chạy đầy đủ `python3 check_production_ready.py` trong WSL2 với Docker và xác minh đạt `PASS 12/12` (43/43 checks).
- **CP6 (Part 3):** Hỏi trợ lý AI hướng dẫn deploy `06-lab-complete/` lên Railway kèm Redis và phân tích `cloudbuild.yaml`/`service.yaml` + so sánh `railway.toml` vs `render.yaml`. Đã tự deploy trên Railway, cấu hình `AGENT_API_KEY` và `REDIS_URL` trên dashboard, tự chạy 4 lệnh `curl` xác nhận `200 / 200 / 401 / 200`, lưu đủ 3 ảnh vào `screenshots/` và tạo `DEPLOYMENT.md`.
- **CP7 (Part 7 Bước 1):** Chạy trực tiếp 7 bài load test (`c=1,10,50,100` và `MOCK_SLOW_RATE=0,0.03,0.1`) cùng eval v1/v2 trên Ubuntu WSL2; hỏi trợ lý AI gợi ý bổ sung 2 entry `jwt` và `hpa` vào `KNOWLEDGE_BASE` trong `mock_llm.py`, sau đó tự chạy lại eval đạt `23/23 (100.0%)`, 0 regression (`✅ PASS`), copy 10 file JSON vào `reports/` và đối chiếu điền khớp 100% số liệu vào `BENCHMARK_REPORT.md`.
- **CP8 (Part 7 Bước 2):** Sửa lỗi thiếu `ENV PYTHONUSERBASE=/home/agent/.local` trong `06-lab-complete/benchmark-observability/production/Dockerfile`, chạy stack Observability với `-p k5-day14-observability`, chạy Locust headless (`scale=1` và `scale=3`, 100 users, 2 phút) xuất `scale_1_stats.csv` và `scale_3_stats.csv`, tự mở trình duyệt chụp đủ 4 ảnh (Grafana, Jaeger slow/error trace, Prometheus Alerts với 2 alert cùng firing), đối chiếu `trace_id` với JSON log và hoàn thiện `BENCHMARK_REPORT.md`, sau đó dọn stack Docker bằng `down -v`.
