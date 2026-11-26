# Benchmark & Observability Report — Day 14

**Họ tên** Nguyễn Tiến Đạt

**Ngày chạy** 26/11/2026

**Môi trường** Linux x86-64, Intel Core i5-10300H (8 luồng), 15 GiB RAM. CP7 chạy Python local. CP8 chạy Docker Compose, mỗi agent giới hạn 0,5 CPU và 256 MiB RAM.

## 1. SLO của agent

| SLI | Ngưỡng | Lý do |
| --- | --- | --- |
| p95 của `POST /ask` | ≤ 500 ms | Theo dõi độ trễ của phần lớn request và phát hiện queueing khi tăng tải. |
| Tỷ lệ lỗi `POST /ask` | ≤ 2% | SLO yêu cầu ít nhất 98% request thành công trong load test. |
| Accuracy trên golden dataset | ≥ 85% trong CI | Gate đề bài chặn regression chất lượng. Lần nghiệm thu sau sửa KB dùng ngưỡng 100%. |

### Exercise 7.1 — Đọc metrics

Các mẫu lấy từ `GET /metrics` sau lượt eval v2 đã sửa:

```text
http_requests_total{method="POST",route="/ask",status="200"} 23.0
agent_in_flight_requests 0.0
agent_question_length_chars_bucket{le="50.0"} 16.0
agent_question_length_chars_count 23.0
```

Counter `http_requests_total` cộng dồn request. Gauge `agent_in_flight_requests` lên hoặc xuống theo số request đang xử lý. Histogram `agent_question_length_chars` phân nhóm độ dài câu hỏi theo bucket. Dùng route template và nhóm `unmatched` để các đường dẫn lạ không tạo hàng nghìn series mới.

## 2. Benchmark hiệu năng

### 2.1 Concurrency vs latency

Mỗi lượt gửi 300 request vào baseline v2 trước khi bổ sung histogram và sửa knowledge base. Giữ nguyên cấu hình cho cả bốn mức concurrency.

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 3.64 | 193.3 | 1667.1 | 1700.1 | 0.67% | FAIL |
| 10 | 45.08 | 190.6 | 218.7 | 1678.3 | 2.00% | PASS |
| 50 | 111.51 | 204.5 | 273.7 | 1713.3 | 0.67% | PASS |
| 100 | 81.23 | 306.8 | 2201.5 | 2526.2 | 1.67% | FAIL |

RPS tăng đến concurrency 50 rồi giảm ở 100, cùng lúc p95 tăng từ 273,7 ms lên 2201,5 ms. Kết quả phù hợp với queueing và tranh chấp tài nguyên ở tải cao. Lượt concurrency 1 cũng trượt p95 do đuôi chậm xuất hiện ngay trong mẫu nhỏ 300 request.

### 2.2 Tail latency

Giữ 300 request và concurrency 20 cho mỗi giá trị `MOCK_SLOW_RATE`.

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) | SLO |
| ---: | ---: | ---: | ---: | --- |
| 0 | 192.4 | 221.9 | 228.4 | PASS |
| 0.03 | 210.5 | 220.3 | 1671.4 | PASS |
| 0.1 | 369.0 | 1691.2 | 1702.5 | FAIL |

Tăng tỷ lệ chậm từ 0 lên 0,03 làm avg tăng 18,1 ms trong khi p99 tăng 1443,0 ms. Khi xác suất chậm lên 0,1, đuôi chậm chiếm đủ mẫu để p95 cũng tăng mạnh. Dùng p95 làm SLO và theo dõi p99 để thấy spike sớm hơn avg.

## 3. Benchmark chất lượng

| Chỉ số | v1 | v2 baseline | v2 đã sửa |
| --- | ---: | ---: | ---: |
| Accuracy | 1/23 (4.3%) | 21/23 (91.3%) | 23/23 (100.0%) |
| Avg tokens / câu | 57.0 | 109.0 | 113.5 |
| Tổng cost (USD) | 0.000403 | 0.000759 | 0.000789 |
| Cost / câu đúng (USD) | 0.00040275 | 0.00003616 | 0.00003430 |
| p95 eval (ms) | 186.8 | 214.2 | 217.2 |
| Quality gate | FAIL (≥ 80%) | PASS (≥ 80%) | PASS (≥ 100%) |

| Câu sai ban đầu | Keyword thiếu | Thay đổi knowledge base |
| --- | --- | --- |
| `security-02` | token, hết hạn, chữ ký | Bổ sung mục JWT và API key, giải thích chữ ký và claim hết hạn. |
| `scaling-03` | cpu, memory, custom metrics | Bổ sung mục HPA và cách chọn metrics để scale pod. |

Retrieval tăng token và p95 của eval, đồng thời giúp trả lời đúng thêm 22 câu từ v1 đến v2 đã sửa. Chi phí mỗi câu đúng giảm từ 0,00040275 USD xuống 0,00003430 USD. Eval cuối với `--min-accuracy 1.0 --baseline reports/eval_v2.json` trả exit code 0, đạt 23/23 và 0 regression.

Để chặn merge, CI khởi động agent, xác nhận `/health`, sau đó chạy lệnh sau. Đặt job eval làm required check của nhánh đích. Lệnh trả exit code 1 nếu accuracy dưới 85% hoặc có câu regression so với baseline. Phép thử v1 so với baseline v2 dùng ngưỡng mặc định 80% và trả exit code 1 với 20 câu regression.

```bash
python eval/run_eval.py --url http://localhost:8002 --min-accuracy 0.85 --baseline ../../../reports/eval_v2.json
```

[Dữ liệu load test và eval](reports/).

## 4. Observability stack

Nginx giữ cổng public của stack local. Prometheus scrape từng agent qua Docker DNS. Grafana đọc Prometheus, và các agent gửi span OTLP sang Jaeger. Sửa đường dẫn package Python trong Dockerfile để tiến trình non-root import được Uvicorn. `promtool test rules` đã trả `SUCCESS`.

### 4.1 Dashboard và metrics (Exercise 7.4)

- [Grafana có tải](screenshots/grafana-dashboard.png)
- [Jaeger trace chậm](screenshots/jaeger-slow-trace.png)
- [Jaeger trace lỗi](screenshots/jaeger-error-trace.png)
- [Prometheus có hai alert đồng thời firing](screenshots/prometheus-alert-firing.png)

Mẫu PromQL 1 phút khi chạy 30 users và hai replica đang hoạt động: avg **244.3 ms**, p95 **296.4 ms**. Chênh lệch **52.2 ms** cho thấy p95 nhạy hơn với phần đuôi trong mẫu này.

| Agent đang hoạt động | RPS `/ask` |
| --- | ---: |
| `192.168.112.4:8000` | 9.20 |
| `192.168.112.8:8000` | 9.13 |

Hai agent xử lý khoảng 50.2% và 49.8% lưu lượng trong mẫu. Nginx chia tải gần đều.
Input đạt khoảng 1396.8 token/s, output khoảng 725.1 token/s. Input gồm system prompt, câu hỏi và đoạn ngữ cảnh retrieval. Output là câu trả lời ngắn.
`GET /metrics` qua Nginx trả `404`. Prometheus scrape endpoint nội bộ của từng agent nên vẫn thu đủ metrics.

### 4.2 Thí nghiệm A–E (Exercise 7.6)

Đo từ lúc áp dụng cấu hình hoặc pause đến lần đầu API Prometheus báo `firing`. Thời gian gồm khởi động lại agent khi có thay đổi, chu kỳ scrape và điều kiện `for` của rule.

| Thí nghiệm | Thay đổi | Alert mới quan sát được | Thời gian → firing | Panel theo dõi |
| --- | --- | --- | ---: | --- |
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 87.1 s | Error rate |
| B | `MOCK_SLOW_RATE=0.3`, giữ `MOCK_ERROR_RATE=0.2` | `AgentHighLatencyP95` | 145.3 s | Latency p95 và p99 |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | 155.2 s | Cost burn rate (USD/giờ) |
| D | `docker pause` 1 trong 2 agent | `AgentInstanceDown` | 38.1 s | Instances up |
| E | `AGENT_VERSION=v1` | Còn `AgentInstanceDown`, `LLMCostBurnRateHigh` từ C/D lúc chuyển đổi. Không có alert theo accuracy. | — | Agent version và retrieval hit ratio |

Ở B, giữ lỗi của A để chụp hai alert cùng firing. Alert lỗi trong ảnh đã bắt đầu từ A. C được đo sau khi alert chi phí từ các lượt tải trước đã hết. Sau D đã unpause agent và xác nhận cả hai target trở lại.

Đổi sang v1 làm mất retrieval và giảm accuracy xuống 1/23 trong eval. Cách phát hiện là chạy eval canary với dữ liệu đại diện, so accuracy và regression với baseline rồi chặn rollout hoặc phát alert chất lượng.

### 4.3 Debug bằng Jaeger (Exercise 7.5)

**Trace chậm** `0412709296438e8385dcd03986918139` trả HTTP 200 và kéo dài **1702.6 ms**. Span LLM `chat mock-llm-small` mất **1676.4 ms**, khoảng **98.5%** thời gian. Đây là trace dài nhất trong bốn probe có tỷ lệ chậm đặt 100% trên agent thử nghiệm riêng.

```json
{"ts": "2026-11-26T14:33:53.643270+00:00", "level": "INFO", "service": "observable-agent", "instance": "0a607acd65ae", "event": "llm_call", "trace_id": "0412709296438e8385dcd03986918139", "span_id": "d155bfe7690ef0f8", "request_id": "173f59c41774", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 81, "output_tokens": 46, "cost_usd": 4e-05, "llm_ms": 1675.5}
```

**Trace lỗi** `ef936400b961d17c0a5e66b11aea561e` trả HTTP 503 trong **114.2 ms**. Span `chat mock-llm-small` ghi trạng thái lỗi và event `exception` khi mock LLM được đặt chắc chắn lỗi cho probe riêng.

```json
{"ts": "2026-11-26T14:34:08.964351+00:00", "level": "INFO", "service": "observable-agent", "instance": "f008669393ed", "event": "llm_error", "trace_id": "ef936400b961d17c0a5e66b11aea561e", "span_id": "d808caae296cf356", "request_id": "519e0692e8d3", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

## 5. Benchmark scaling với Locust

Mỗi lượt chạy headless 2 phút, ramp 10 users/s tới 100 users. Bảng lấy dòng `POST /ask` trong CSV để latency của endpoint health không trộn vào phép đo.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 57.91 | 200 | 1100 | 1700 | 62 |
| 3 | 59.80 | 200 | 250 | 1700 | 73 |

Scale từ 1 lên 3 replica tăng RPS `/ask` 3.3%, giảm p95 từ 1100 xuống 250 ms và giữ p99 1700 ms. Mức cải thiện p95 phù hợp với giảm queueing ở agent. Độ trễ mock LLM ở phần đuôi vẫn nằm trong mỗi call. Locust có thời gian chờ giữa các lượt, nên với cùng 100 users, RPS không tăng theo tỷ lệ replica.

Dòng `Aggregated` ghi 63.54 và 65.71 RPS. Cả hai lệnh trả exit code 1 vì có response `503` do lỗi mô phỏng. CSV ghi đủ số lỗi.

[CSV 1 agent](benchmark-results/scale_1_stats.csv) · [CSV 3 agent](benchmark-results/scale_3_stats.csv)

## 6. Kết luận

1. Theo dõi p95 và p99 giúp thấy phần đuôi bị avg che khuất khi request chậm hiếm.
2. Eval theo baseline giúp phân biệt lỗi chất lượng với lỗi availability và cho phép chọn theo chi phí mỗi câu đúng.
3. Dashboard chỉ ra thời điểm thay đổi, trace chỉ ra bước tốn thời gian, và `trace_id` nối trace với log gốc.

Trong production, thêm tỷ lệ lỗi và thời gian chờ theo nhà cung cấp LLM, độ trễ retrieval và alert burn rate theo nhiều cửa sổ. Dùng bộ eval canary sau deploy để phát hiện regression chất lượng.
