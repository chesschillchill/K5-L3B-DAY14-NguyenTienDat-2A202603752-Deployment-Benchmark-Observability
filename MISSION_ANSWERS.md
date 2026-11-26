# MISSION_ANSWERS — Day 14

## Part 1 — Localhost vs Production (CP1)

### Exercise 1.1

| #   | Anti-pattern                                                                                                     | Dòng code (`01-localhost-vs-production/develop/app.py`)                                                                                   |
| --- | ---------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | **API key + DB credentials hardcode** — push lên GitHub là lộ key ngay                                           | `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` (dòng 17), `DATABASE_URL = "...admin:password123@localhost:5432/mydb"` (dòng 18) |
| 2   | **Không có config management** — `DEBUG`, `MAX_TOKENS` viết cứng, không đọc từ env                               | `DEBUG = True` (dòng 21)                                                                                                                  |
| 3   | **`print()` thay cho logging, và log ra secret** — không parse được bằng log aggregator, lộ key trong log        | `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` (dòng 34)                                                                                 |
| 4   | **Không có health check endpoint** — platform không biết agent sống hay chết để restart                          | không có `/health`, `/ready` trong toàn file (comment dòng 42–43)                                                                         |
| 5   | **Port + host cố định, không đọc từ env** — Railway/Render inject `PORT` qua env var, app này sẽ không nhận được | `uvicorn.run(..., host="localhost", port=8000, ...)` (dòng 51–52)                                                                         |
| 6   | **Debug reload bật cứng** — `reload=True` tốn tài nguyên và không an toàn trong production                       | `reload=True` (dòng 53)                                                                                                                   |

### Exercise 1.2

```text
$ curl -i -X POST 'http://127.0.0.1:18001/ask?question=Hello'
HTTP/1.1 200 OK
{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

Bản develop nhận tham số `question` qua query. Các hạn chế khi chạy production được phân tích ở Exercise 1.1.

### Exercise 1.3

| Feature      | Basic (develop)                                                        | Advanced (production)                                          | Tại sao quan trọng?                                                                                                                                         |
| ------------ | ---------------------------------------------------------------------- | -------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Config       | Hardcode trong code (`OPENAI_API_KEY` dòng 17, `DEBUG = True` dòng 21) | Đọc từ environment variables qua `config.py` (`settings`)      | 12-Factor: mỗi môi trường (dev/staging/prod) có config riêng; không lộ secret khi push code; đổi config không phải sửa code                                 |
| Health check | Không có                                                               | `GET /health` (liveness), `GET /ready` (readiness)             | Platform gọi định kỳ để biết container còn sống; trả non-200 thì platform restart; readiness trả 503 khi chưa sẵn sàng để load balancer không route traffic |
| Logging      | `print()`, log cả API key (dòng 34)                                    | Structured JSON logging, chỉ log metadata (độ dài câu hỏi, IP) | JSON log parse được bằng Datadog/Loki/Prometheus; không lộ secret trong log                                                                                 |
| Shutdown     | Đột ngột, không xử lý signal                                           | `lifespan` + handler `SIGTERM` (dòng 180–189)                  | Khi platform tắt container, request đang chạy được hoàn thành trước — không mất request giữa chừng                                                          |
| Binding      | `host="localhost"` (dòng 51)                                           | `host="0.0.0.0"` từ settings                                   | Trong container, `localhost` chỉ nhận kết nối nội bộ; `0.0.0.0` mới nhận traffic từ bên ngoài                                                               |
| Port         | Cứng `port=8000` (dòng 52)                                             | Đọc từ `PORT` env var                                          | Railway/Render inject `PORT` tự động; port cứng sẽ không chạy được trên cloud                                                                               |
| Debug        | `reload=True` cứng (dòng 53)                                           | `reload=settings.debug`, chỉ bật khi `DEBUG=true`              | Reload tốn tài nguyên, không ổn định trong production                                                                                                       |

## Part 2

### Exercise 2.1

1. Base image là `python:3.11`.
2. Working directory: `/app`
3. COPY requirements.txt để tận dụng cache layer
4. `CMD` cung cấp lệnh mặc định hoặc tham số mặc định cho `ENTRYPOINT`. Tham số sau tên image trong `docker run` thay thế `CMD`. Dùng `docker run --entrypoint ...` để đổi chương trình khởi động.

### Exercise 2.2

- Disk usage: 1.67 GB
- Content size: 426 MB

Gọi trực tiếp container `my-agent:develop` qua cổng host 18002.

```text
$ curl -i -X POST 'http://127.0.0.1:18002/ask?question=What%20is%20Docker%3F'
HTTP/1.1 200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3 — Multi-stage build

1. **Stage 1 (`builder`)** dùng `python:3.11-slim`, cài `gcc` và `libpq-dev`, rồi cài các thư viện trong `requirements.txt` bằng `pip install --user` vào `/root/.local`.
2. **Stage 2 (`runtime`)** bắt đầu từ `python:3.11-slim`, chép các thư viện đã cài sang `/home/appuser/.local`, thêm `main.py` và `mock_llm.py`, rồi chạy Uvicorn bằng user `appuser`.
3. **Vì sao image nhỏ hơn?** Bản develop dùng base image đầy đủ `python:3.11`. Bản production dùng base `slim` và chỉ lấy thư mục thư viện Python từ `builder`, nên các layer chứa `gcc` và `libpq-dev` không đi vào image cuối.

| Image                            | Disk usage | Content size |
| -------------------------------- | ---------: | -----------: |
| Develop (`my-agent:develop`)     |    1.67 GB |       426 MB |
| Production (`my-agent:advanced`) |     240 MB |      57.4 MB |

Production giảm khoảng **85,6% disk usage** và **86,5% content size** so với develop.

### Exercise 2.4 — Docker Compose

```text
Client → Nginx:80 → agent:8000 (FastAPI)
                       ├─ redis:6379   (cache / rate limiting)
                       └─ qdrant:6333  (vector database)
```

Nginx proxy HTTP tới `agent` qua mạng `internal`. Agent đợi Redis và Qdrant healthy rồi mới khởi động. Hai địa chỉ được cấu hình qua biến môi trường, nhưng `/health` và `/ask` hiện chưa dùng chúng.

| Request qua Nginx                       | Kết quả thực tế                                                                          |
| --------------------------------------- | ---------------------------------------------------------------------------------------- |
| `GET /health`                           | `200 OK`, `status: ok`                                                                   |
| `POST /ask` với `Explain microservices` | `200 OK`, `answer: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.` |

## Part 3 — Cloud Deployment

### Exercise 3.2 — Render (nền tảng chính)

Agent trong `06-lab-complete/` chạy trên Render Free cùng Redis nội bộ. Railway đã từ chối lần upload vì workspace bị giới hạn. CP6 cho phép chọn một trong hai nền tảng. [Yêu cầu CP6](CHECKPOINTS.md)

URL public: [https://day14-agent-ewgu.onrender.com](https://day14-agent-ewgu.onrender.com). Kết quả HTTPS: `/health` → `200`, `/ready` → `200`, `POST /ask` thiếu key → `401`, có key đúng → `200`. [Lệnh test và minh chứng](DEPLOYMENT.md)

### So sánh `railway.toml` và `render.yaml`

| Hạng mục | [Railway `railway.toml`](06-lab-complete/railway.toml) | [Render `render.yaml`](06-lab-complete/render.yaml) |
| --- | --- | --- |
| Phạm vi cấu hình | Hai bảng TOML `[build]` và `[deploy]` cấu hình cách build và kiểm tra agent. Redis được tạo riêng trên nền tảng. | Blueprint YAML dùng `services` để khai báo web service và Key Value trong cùng vùng Singapore, cùng gói Free. |
| Build và health check | `builder = "DOCKERFILE"`, `healthcheckPath = "/health"`, `healthcheckTimeout = 30`. Khi upload bằng CLI, chọn thư mục Part 6 làm gốc bản upload. | `runtime: docker`, `rootDir: 06-lab-complete`, `healthCheckPath: /health`. Render tìm Dockerfile trong thư mục Part 6 khi build từ repo. |
| Biến môi trường và secrets | Đặt `AGENT_API_KEY` trong Variables của agent và trỏ `REDIS_URL` tới Redis nội bộ đã tạo. | Blueprint có thể sinh `AGENT_API_KEY` bằng `generateValue` và lấy `REDIS_URL` qua `fromService.connectionString`. Bản đang chạy dùng biến môi trường đặt qua Render CLI. |

Hai cấu hình cùng phục vụ một agent Docker và cùng kiểm tra `/health`. Khác biệt chính là file Railway cấu hình build/deploy của agent, còn Blueprint Render mô tả cả agent, Redis và cách nối chúng. Hai file mẫu trong `03-cloud-deployment/` dùng Uvicorn trực tiếp. Mẫu Railway chọn Nixpacks và khai báo chính sách restart. Mẫu Render chọn runtime Python, lệnh cài dependencies, auto-deploy và dịch vụ Redis. [Mẫu Railway](03-cloud-deployment/railway/railway.toml) · [Mẫu Render](03-cloud-deployment/render/render.yaml) · [Rubric Part 3](RUBRIC.md#part-3--cloud-deployment-8-điểm)

### Exercise 3.3 — Pipeline Cloud Run

1. [`cloudbuild.yaml`](03-cloud-deployment/production-cloud-run/cloudbuild.yaml) cài dependencies và chạy `pytest tests/` trong container Python 3.11.
2. Bước build tạo Docker image với hai tag `$COMMIT_SHA` và `latest`, sau đó bước push đưa cả hai tag lên registry.
3. Bước deploy dùng `gcloud run deploy` với image theo commit ở `asia-southeast1`. Lệnh cấu hình môi trường production, secret từ Secret Manager và giới hạn 1–10 instance.
4. [`service.yaml`](03-cloud-deployment/production-cloud-run/service.yaml) là cấu hình khai báo riêng với image tag `latest`, cổng 8000, giới hạn tài nguyên, concurrency và probe `/health`, `/ready`. Bước deploy trong pipeline chạy các cờ CLI trực tiếp.

## Part 4 — API Security

Test trên localhost trong `04-api-gateway/` với mock LLM. Các đoạn `curl -i` bên dưới giữ status, header liên quan và body. API key và JWT không xuất hiện trong kết quả.

### Exercise 4.1 — API key

`POST /ask` gắn dependency `Depends(verify_api_key)`. Dependency đọc header `X-API-Key` và so với `AGENT_API_KEY`. Khi đổi key, cập nhật biến môi trường trên server, khởi động lại app để đọc giá trị mới và cập nhật key ở các client.

```text
# Thiếu key
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

# Key sai
HTTP/1.1 403 Forbidden
content-type: application/json

{"detail":"Invalid API key."}

# Key đúng
HTTP/1.1 200 OK
content-type: application/json

{"question":"what is docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 4.2 — JWT

`POST /auth/token` xác thực tài khoản mẫu `student`, trả HTTP 200 và cấp JWT Bearer có thời hạn 60 phút. API kiểm tra chữ ký và hạn dùng của JWT, rồi đọc tên người dùng và role từ token.

```text
# Thiếu Bearer token
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}

# Bearer token hợp lệ
HTTP/1.1 200 OK
content-type: application/json

{"question":"what is docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}
```

### Exercise 4.3 — Rate limiting

App dùng **sliding window** 60 giây. Mỗi lần gọi, limiter loại timestamp ngoài cửa sổ rồi đếm các request còn lại. App chọn quota dựa trên role trong JWT đã xác minh: **10 request/phút** cho student và **100 request/phút** cho admin. Admin vẫn chịu quota của role admin.

Chạy 20 request liên tiếp bằng token `student` sau khi khởi động lại app để cửa sổ ban đầu trống. Request 1–10 trả `200`, request 11–20 trả `429`.

```text
# Request 11
HTTP/1.1 429 Too Many Requests
retry-after: 59
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4 — Cost guard

Trước khi gọi mock LLM, app tính chi phí ước tính từ số token đầu vào và mức token đầu ra tối đa của bộ câu trả lời mẫu. Giới hạn tháng là **10 USD/người**. Redis dùng khóa `part4:budget:<user_id>:<YYYY-MM>`, hết hạn lúc 00:00 UTC ngày đầu tháng tiếp theo. Script Lua kiểm tra và ghi số tiền trong một thao tác nguyên tử. Tiền được lưu bằng đơn vị một phần tỷ USD để so sánh chính xác tại biên. Thống kê chi phí theo ngày của bản demo vẫn được ghi riêng.

- Trừ đúng 10 USD được chấp nhận. Thêm 0,000000001 USD bị từ chối. Người dùng khác vẫn có ngân sách riêng.
- 16 phép trừ đồng thời, mỗi phép 1 USD, cho kết quả 10 được chấp nhận và 6 bị từ chối. Redis lưu tổng đúng 10 USD.
- Thử với tháng UTC kế tiếp cho ngân sách mới. Mô phỏng gần hết ngân sách trên Redis tạm cho kết quả request vừa đủ trả `200`; request kế tiếp và request sau khi restart agent đều trả `402`.
- Khi Redis dừng, request trả `503` trước bước gọi mock LLM.

```text
# Hết ngân sách tháng
HTTP/1.1 402 Payment Required
content-type: application/json

{"detail":"Monthly budget exceeded (10 USD per user)"}

# Sau khi restart agent
HTTP/1.1 402 Payment Required
content-type: application/json

{"detail":"Monthly budget exceeded (10 USD per user)"}

# Redis mất kết nối
HTTP/1.1 503 Service Unavailable
content-type: application/json

{"detail":"Monthly budget storage unavailable"}
```

## Part 5 — Scaling & Reliability

Chạy trên localhost với mock LLM trong `05-scaling-reliability/`. Các kết quả dưới đây lấy từ lần kiểm tra stack Compose có ba replica của agent.

### Exercise 5.1 — Liveness và readiness

| Trạng thái Redis | `GET /health` qua Nginx | `GET /ready` qua Nginx |
| --- | --- | --- |
| Đang chạy | `200`, `status: ok` | `200` |
| Đã dừng | `200`, `status: degraded` | `503` |

Liveness xác nhận tiến trình còn phản hồi HTTP. Readiness kiểm tra Redis bằng `PING` vì agent cần Redis để lưu lịch sử chat.

### Exercise 5.2 — Graceful shutdown

Chạy bản develop và gọi `POST /ask?question=Long%20task`. Đợi `/ready` báo `in_flight_requests: 1`, rồi gửi `SIGTERM` đến tiến trình Uvicorn. Request đang xử lý trả `200`, log có `Shutdown complete` và tiến trình thoát với mã `0` sau **3,13 giây**. Uvicorn đợi request đang chạy hoàn tất trước khi gọi bước shutdown của FastAPI.

### Exercise 5.3 — Session stateless

Agent dùng chung Redis làm nơi lưu session, với TTL 3600 giây từ lượt chat cuối. Mỗi replica tra cứu theo `session_id`. Redis transaction ghi trọn cặp câu hỏi/câu trả lời và cập nhật số lượt, kể cả khi nhiều replica ghi cùng session. Lịch sử giữ tối đa 20 thông điệp gần nhất.

Kiểm tra 5 request đồng thời cho cùng một session đã có lượt đầu. Cả 5 trả `200`, nhận các số lượt 2–6, và lịch sử chứa đủ 12 thông điệp theo cặp. Khi Redis dừng, `POST /chat` trả `503` để tránh tạo lịch sử riêng trong RAM của từng replica.

### Exercise 5.4 — Nginx load balancing

Chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` trong `05-scaling-reliability/production/`. Compose báo 3 agent healthy. Gửi 10 request `POST /chat` qua `localhost:8080`, tất cả trả `200`. Phân bố theo trường `served_by`:

| Instance | Số request |
| --- | ---: |
| `instance-09c5cc` | 3 |
| `instance-41c680` | 4 |
| `instance-ce427c` | 3 |

Nginx làm mới địa chỉ replica qua Docker DNS và chuyển sang replica khác khi lỗi kết nối. Mã `503` từ agent được trả về client, vì Redis là dependency dùng chung cho tất cả replica.

### Exercise 5.5 — Session vẫn còn khi một agent dừng

`python test_stateless.py` gửi 5 câu hỏi cùng một session qua cả 3 instance. API trả lại đủ **10 thông điệp**. Sau đó dừng riêng container của `instance-ce427c` và gửi tiếp vào cùng `session_id`. Replica `instance-41c680` xử lý request mới, trả `200` và `turn: 6`. History giữ nguyên 10 thông điệp ban đầu và tăng lên **12**.

## Part 6 — Production Readiness

Kết quả chạy lại đầy đủ `python check_production_ready.py` với Docker trên code khớp commit Render `ca40df9`. Image đo được 273 MB, `docker stop` mất 0,8 giây và trả exit code 0.

Trên Docker Compose local, `/health` và `/ready` trả `200`, còn `POST /ask` trả `401` khi thiếu key và `200` khi key đúng. Sau một request hợp lệ, 12 request song song trả 9 mã `200` và 3 mã `429`, đúng giới hạn 10 request/phút.

```text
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
```

Kiểm tra hợp đồng local: thiếu hoặc sai API key trả `401`. JSON hỏng, thiếu trường `question`, chuỗi rỗng, sai kiểu hoặc vượt 2000 ký tự đều trả `422` dạng JSON, không kèm stack trace. Khi Redis không kết nối được, `/ready` trả `503`.

Đã chạy lại bốn request CP6 trên URL Render, lần lượt nhận `200`, `200`, `401`, `200`. [Lệnh kiểm tra và ảnh minh chứng](DEPLOYMENT.md).

## AI log

- Yêu cầu: làm Exercise 3.1, sau đó xác nhận cho AI triển khai cả Part 6 trước khi deploy.
- AI đã cài đặt agent, cấu hình Docker Compose và Railway, chạy bộ chấm đầy đủ và thử bốn request của CP6 trên Compose local. AI kiểm tra trạng thái Railway bằng CLI, sau đó deploy agent và Redis qua Render Free với quyền do học viên cấp rồi xác nhận bốn mã HTTP qua URL public.
- Part 4: học viên yêu cầu lên kế hoạch và thực hiện cả 4 bài. AI nối cost guard theo tháng vào `/ask`, chạy `curl -i` trên localhost và kiểm tra Redis bằng dữ liệu kiểm thử tạo riêng.
- Đối soát Part 3: AI kiểm tra các tiêu chí trong rubric và CP6, đối chiếu cấu hình Railway/Render trong repo rồi bổ sung phần mô tả pipeline Cloud Run từ hai file mẫu.
- Part 5: học viên yêu cầu lên kế hoạch và thực hiện Exercise 5.1–5.5. AI cập nhật xử lý shutdown, session Redis và Nginx, chạy script có sẵn và kiểm chứng riêng trường hợp dừng một replica hoặc Redis.
- Kiểm tra lại Part 6: AI đối chiếu code với commit deploy, chạy đủ bộ chấm Docker, thử các input lỗi và xác minh bốn request CP6 qua Render.
- Bổ sung 1.2 và 2.2: AI chạy app develop và container develop trên các cổng local riêng, ghi response thực tế của `/ask` và sửa phần giải thích Dockerfile ở 2.1.
- Part 7: AI thêm histogram độ dài câu hỏi, chạy baseline và quality gate, bổ sung hai mục knowledge base dựa trên eval, chạy Locust và đối chiếu metrics, alert, trace với dữ liệu thật. [Báo cáo Part 7](BENCHMARK_REPORT.md)
- Phần tự sửa và tự kiểm tra của học viên: bổ sung sau khi tự chạy lại và đối chiếu với mã nguồn.
