# Benchmark & Observability Report — Day 14

> Mọi con số dưới đây được trích trực tiếp từ các file JSON trong `reports/` và CSV trong `benchmark-results/`.

**Họ tên:** Phạm Thế Hùng (MSSV: 2A202603778)
**Ngày chạy:** 26/11/2026
**Môi trường:** Windows + WSL2 Ubuntu (Python 3.14.4), Docker Desktop 29.7.2 / Docker Compose v5.3.1

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
| :--- | :--- | :--- |
| p95 latency `/ask` | `≤ 500 ms` | Đảm bảo 95% request nhận phản hồi trong tối đa 500 ms (mock LLM base ~120–180ms + retrieval ~20ms), tránh để tail latency âm thầm làm giảm trải nghiệm |
| Error rate `/ask` | `≤ 2.0%` | Cho phép sai số upstream nhỏ (`MOCK_ERROR_RATE=0.01` ~1%), vẫn giữ error budget 2% để cảnh báo sớm khi upstream lỗi bất thường |
| Accuracy trên golden dataset | `≥ 85%` (mục tiêu chất lượng: `100%` không regression) | Đảm bảo agent trả lời đúng các câu hỏi cốt lõi trước khi deploy; mọi PR làm giảm accuracy so với baseline sẽ bị chặn merge |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2, 300 requests/mức)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
| ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| 1 | 4.08 | 191.5 | 221.2 | 1703.8 | 0.33% | ✅ PASS |
| 10 | 38.09 | 191.0 | 221.2 | 1696.4 | 2.00% | ✅ PASS (chạm ngưỡng lỗi) |
| 50 | 68.38 | 283.1 | 1563.8 | 2315.7 | 0.67% | ❌ FAIL (p95 > 500ms) |
| 100 | 44.14 | 956.9 | 4133.5 | 4634.8 | 0.00% | ❌ FAIL (p95 > 500ms) |

**Nhận xét:** RPS **không** tăng tuyến tính theo concurrency: từ `c=1` (4.08 req/s) lên `c=10` (38.09 req/s) tăng gần tuyến tính (~9.3x) vì I/O async chưa bão hòa; lên `c=50` tăng chậm lại (68.38 req/s) và p95 vọt lên 1563.8 ms; tới `c=100` RPS thậm chí **giảm** xuống 44.14 req/s còn p95 tăng vọt lên 4133.5 ms. Nguyên nhân là 1 process uvicorn duy nhất bị nghẽn event loop / hàng đợi kết nối và tài nguyên CPU khi quá nhiều request đồng thời chen nhau xử lý.

### 2.2 Tail latency (`--requests 300 --concurrency 20`)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
| :--- | ---: | ---: | ---: |
| 0 | 192.6 | 222.5 | 246.5 |
| 0.03 (mặc định) | 235.5 | 246.7 | 1683.6 |
| 0.1 | 305.2 | 1671.0 | 1709.2 |

**Nhận xét:** **p99** (và khi tỷ lệ chậm lên 10% thì cả **p95**) là các chỉ số nhạy nhất với request chậm: khi `MOCK_SLOW_RATE` tăng từ `0` lên `0.03`, `avg` chỉ tăng nhẹ từ `192.6 ms` lên `235.5 ms` (+22%) trong khi `p99` nhảy vọt gần **7 lần** (`246.5 ms` → `1683.6 ms`); lên `0.1` thì `p95` cũng vọt lên `1671.0 ms` (vi phạm SLO). SLO **không nên đặt theo average** vì số trung bình bị làm mịn bởi đa số request nhanh và che giấu hoàn toàn trải nghiệm tệ của nhóm người dùng ở đuôi phân phối (tail latency).

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
| :--- | ---: | ---: | ---: |
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | **100.0% (23/23)** |
| Avg tokens / câu | 57.4 | 108.8 | 113.8 |
| Tổng cost (USD) | \$0.000408 | \$0.000758 | \$0.000792 |
| Cost / câu đúng (USD) | \$0.00040815 | \$0.00003607 | **\$0.00003443** |
| Quality gate | ❌ FAIL | ✅ PASS (≥ 80%) | ✅ **PASS (100%, 0 regression)** |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
| :--- | :--- | :--- |
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry về `jwt` (phân biệt JWT với API key: token có chữ ký số, chứa thông tin user và thời điểm hết hạn) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` (và đồng bộ sang `production/utils/mock_llm.py`) |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry về `hpa` / `kubernetes` / `autoscal` (Kubernetes HPA tự động scale pod theo CPU, memory hoặc custom metrics) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` (và đồng bộ sang `production/utils/mock_llm.py`) |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
- Agent v2 thêm bước retrieval từ Knowledge Base nên latency p95 tăng nhẹ (+22.6 ms, từ `188.8 ms` lên `211.4 ms`), avg tokens tăng gần gấp đôi (`57.4` → `108.8`), tổng chi phí tăng ~1.86x (`\$0.000408` → `\$0.000758`).
- Tuy nhiên accuracy tăng vượt trội từ `4.3%` lên `91.3%` (và `100.0%` sau khi bổ sung KB). Nếu nhìn theo chỉ số **cost / câu đúng**, v2 sau sửa KB chỉ tốn **\$0.00003443 / câu đúng** — **rẻ hơn ~11.8 lần** so với v1 (`\$0.00040815 / câu đúng`). Vì vậy "cost / câu đúng" phản ánh đúng giá trị thực tế hơn "cost / câu".

**Cách dùng exit code của `run_eval.py` làm Quality Gate trong CI để chặn merge:**
- Script `eval/run_eval.py` trả về **exit code `0`** khi đạt ngưỡng `--min-accuracy` và **0 regression** so với `--baseline`, ngược lại trả về **exit code `1`**.
- Trong GitHub Actions (`.github/workflows/eval.yml` chạy ở event `pull_request`), bước kiểm tra bật agent v2 và chạy:
  ```bash
  python eval/run_eval.py --url http://localhost:8000 --min-accuracy 0.85 --baseline reports/eval_v2.json
  ```
  Khi PR làm accuracy tụt dưới 85% hoặc làm hỏng câu từng pass ở baseline, lệnh thoát với mã `1` → CI job báo fail → Branch Protection Rule tự động chặn merge PR vào `main`.

---

## 4. Observability stack (production)

### 4.1 Screenshot & quan sát Exercise 7.4

- [x] Dashboard Grafana khi đang có tải ([screenshots/grafana-dashboard.png](screenshots/grafana-dashboard.png))
- [x] Một trace chậm trong Jaeger ([screenshots/jaeger-slow-trace.png](screenshots/jaeger-slow-trace.png))
- [x] Một trace lỗi trong Jaeger ([screenshots/jaeger-error-trace.png](screenshots/jaeger-error-trace.png))
- [x] Trang Alerts của Prometheus với **2 alert cùng `FIRING`** ([screenshots/prometheus-alert-firing.png](screenshots/prometheus-alert-firing.png))

**Trả lời các câu hỏi Exercise 7.4 (quan sát trên Grafana & Nginx):**
1. **p95 và avg khi có tải:** Trong giai đoạn chạy tải Locust (`scale=1` và `scale=3`), trên dashboard Grafana `p95` ở mức ~230–250 ms (gần với `avg` ~213–235 ms), trong khi `p99` vọt lên ~1700–1800 ms do 3% request rơi vào tail latency (`MOCK_SLOW_RATE=0.03`). Khoảng cách lớn giữa `avg` và `p99` cho thấy một nhóm nhỏ request rất chậm bị che khuất bởi giá trị trung bình.
2. **Panel "Requests/s theo instance":** Khi scale nhiều instance, Nginx phân phối đều traffic theo round-robin giữa các instance (các đường gần như trùng nhau ~30 req/s mỗi instance khi chạy 2–3 instance); khi 1 instance bị pause thì traffic tự dồn sang các instance còn lại.
3. **Vì sao input tokens/s lớn hơn output tokens/s?** Vì mỗi request `POST /ask` phải gửi kèm `SYSTEM_PROMPT` + tài liệu context lấy từ Knowledge Base (RAG retrieval ở agent v2) + câu hỏi người dùng làm input, nên số `input_tokens` (đặc biệt trên agent v2) luôn lớn hơn số `output_tokens` của câu trả lời ngắn gọn.
4. **`curl -i http://localhost:8080/metrics` trả về gì? Vì sao?** Trả về **`HTTP/1.1 404 Not Found`** (từ Nginx). Lý do: Nginx cố tình không expose `/metrics` ra bên ngoài internet để tránh lộ thông tin nội bộ hệ thống; chỉ Prometheus nằm cùng mạng nội bộ `obs_net` mới scrape trực tiếp `agent:8000/metrics`.

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
| :--- | :--- | :--- | :--- | :--- |
| A | `MOCK_ERROR_RATE=0.25` (mô phỏng > 5% lỗi) | `AgentHighErrorRate` (`for: 1m`, error rate > 5%) | ~75 giây (~15s vượt ngưỡng + `for: 1m`) | **Error rate** (đỏ > 20–31%), **Requests/s theo status code** (đường `503` tăng) |
| B | `MOCK_SLOW_RATE=0.3` (mô phỏng 30% chậm) | `AgentHighLatencyP95` (`for: 2m`, p95 > 1s) | ~2 phút 15 giây (theo rule `for: 2m`) | **Latency /ask — p50 / p95 / p99** (p95 vượt đường đỏ 1s) |
| C | `LLM_MODEL=mock-llm-large` (hoặc tải cao Locust > \$2/giờ) | `LLMCostBurnRateHigh` (`for: 2m`, burn rate > \$2/giờ) | Đã quan sát firing trong tải Locust (~2 phút 15 giây khi burn rate đạt ~\$6/giờ) | **Cost burn rate (USD/giờ)** (vượt đường đỏ \$2/giờ), **LLM cost (1h)** |
| D | `docker pause k5-day14-observability-agent-3` | `AgentInstanceDown` (`for: 30s`, `up == 0`) | **~49 giây** (1 chu kỳ scrape + `for: 30s`) | **Instances up** (giảm từ 3 xuống 2), **Requests/s theo instance** |
| E | `AGENT_VERSION=v1` | Không có alert nào firing (latency/error rate vẫn bình thường) | Không firing | **Retrieval hit ratio (agent v2)** / **Phiên bản đang chạy** |

*(Ảnh `screenshots/prometheus-alert-firing.png` chụp thời điểm **2 alert cùng đang FIRING đồng thời**: `AgentHighErrorRate` và `AgentInstanceDown`.)*

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**
- Sự cố giảm chất lượng trả lời (như rollback nhầm sang `v1`, hỏng RAG retrieval hoặc thay đổi prompt) là **silent failure**: HTTP vẫn trả `200 OK`, latency thậm chí nhanh hơn và chi phí rẻ hơn, nên các alert hạ tầng (error rate, latency, up/down) không bắt được.
- Để phát hiện trong production cần kết hợp:
  1. **CI/CD Eval Quality Gate** chạy golden dataset (`eval/run_eval.py`) trước mọi lần deploy để chặn regression.
  2. **Theo dõi metric nghiệp vụ/AI** trên Prometheus/Grafana như `retrieval_hit_ratio` (tụt về 0% ngay khi mất RAG), `agent_version`, và phân bố độ dài câu trả lời.
  3. **Online evaluation / Canary & user feedback** (tỷ lệ thumbs-down, LLM-as-a-judge sampling định kỳ trên traffic thật).

### 4.3 Debug bằng trace

Chọn trace trong [screenshots/jaeger-slow-trace.png](screenshots/jaeger-slow-trace.png):

- `trace_id`: `e315378711dfe7c7cc0cae9da189f082`
- Tổng thời gian: **327 ms** (trong log HTTP: `326.3 ms`)
- Span chiếm nhiều thời gian nhất (leaf span): **`chat mock-llm-small`** (**144 ms**, chiếm **44.0%** tổng thời gian request; bao gồm trong parent span `agent.run` 235 ms — 71.9%, còn lại `agent.retrieve_context` 91.7 ms — 28.0%)
- Dòng log JSON tương ứng (grep theo `trace_id` `e315378711dfe7c7cc0cae9da189f082` từ `docker compose -p k5-day14-observability logs agent`):

```json
{"ts": "2026-11-26T08:46:10.798635+00:00", "level": "INFO", "service": "observable-agent", "instance": "e77ab714c70e", "event": "http_request", "trace_id": "e315378711dfe7c7cc0cae9da189f082", "span_id": "086f91d7552535d2", "request_id": "fd9fb70e156b", "method": "POST", "route": "/ask", "status": 200, "ms": 326.3}
```

Trace lỗi đối chiếu trong [screenshots/jaeger-error-trace.png](screenshots/jaeger-error-trace.png) (`trace_id`: `21ff82b3dcadce542d3662a1fe1d7767`, HTTP `503`):
```json
{"ts": "2026-11-26T08:45:02.157847+00:00", "level": "INFO", "service": "observable-agent", "instance": "b3a371fcdf87", "event": "llm_error", "trace_id": "21ff82b3dcadce542d3662a1fe1d7767", "span_id": "91fa6f78265e623d", "request_id": "df74e7b11506", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số liệu trích trực tiếp từ [benchmark-results/scale_1_stats.csv](benchmark-results/scale_1_stats.csv) và [benchmark-results/scale_3_stats.csv](benchmark-results/scale_3_stats.csv) (dòng `Aggregated` — kèm chi tiết `POST /ask`):

| Số instance | RPS (Aggregated / `/ask`) | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 65.94 (59.96) | 190 | 230 | 1700 | 84 / 7885 (1.07%) |
| 3 | 66.15 (60.38) | 190 | 230 | 1700 | 65 / 7909 (0.82%) |

**Giải thích kết quả:**
- Scale từ 1 lên 3 instance **không làm giảm p95/p99** (`230 ms` / `1700 ms` giữ nguyên) và RPS gần như không đổi (`65.94` → `66.15 req/s`).
- **Nút thắt nằm ở đâu?** Với 100 user có `wait_time` giữa các request và agent chạy bất đồng bộ (`async/await`), 1 container uvicorn chưa bị nghẽn CPU; nút thắt thực sự nằm ở **I/O latency của upstream LLM** (~120–180ms + 3% request tail chậm 1500ms). Tăng số instance agent giúp tăng tính sẵn sàng (High Availability — 1 instance chết hệ thống vẫn chạy) và sức chứa khi CPU/RAM bão hòa, chứ không rút ngắn thời gian chờ từ LLM provider.

---

## 6. Kết luận

- **3 điều học được về benchmark & observability:**
  1. **Không bao giờ đánh giá hiệu năng chỉ bằng average:** Tail latency (`p95`/`p99`) mới phản ánh đúng trải nghiệm người dùng tệ nhất và là cơ sở đặt SLO.
  2. **Chất lượng AI phải đo bằng Eval + Cost per correct answer:** Agent v2 tốn nhiều token hơn v1 nhưng rẻ hơn ~11.8 lần tính trên mỗi câu trả lời đúng, và cần Quality Gate (exit code) trong CI để chống silent regression.
  3. **3 trụ cột Observability (Metrics + Traces + Structured JSON Logs) bổ trợ cho nhau:** Prometheus/Grafana phát hiện xu hướng & bắn alert (`for:` tránh báo giả), Jaeger chỉ rõ span chậm/lỗi, còn `trace_id` trong JSON log nối thẳng từ alert/log sang đúng trace cần debug.
- **Nếu đưa agent này lên production thật, nên thêm metric / alert nào nữa?**
  - **Metric:** Rate-limit hit rate (`429` theo API key/tier), Redis latency & connection pool saturation, thời gian **TTFT** (Time To First Token) nếu bật streaming, và điểm đánh giá chất lượng online (`retrieval_hit_ratio`, tỷ lệ fallback/empty context).
  - **Alert:** Cảnh báo sớm khi `retrieval_hit_ratio` tụt mạnh (phát hiện lỗi RAG/KB), khi ngân sách LLM đạt 80% daily/monthly budget, và khi Redis readiness fail (`/ready` trả 503).
