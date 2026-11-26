# Deployment — Day 14 CP6

## URL public

[https://day14-agent-ewgu.onrender.com](https://day14-agent-ewgu.onrender.com)

Agent Part 6 chạy trên Render Free tại Singapore từ nhánh `day14-render-deploy`, commit `ca40df9`. Redis tương thích Render Key Value chạy cùng vùng và chỉ cho phép truy cập nội bộ. [Render deployment](https://dashboard.render.com/web/srv-dc40fuh5efls73cmvu10/deploys/dep-dc40fv15efls73cmvv5g)

Nền tảng được chuyển sang Render (Exercise 3.2, được CP6 chấp nhận) sau khi Railway chặn `railway up` ở bước upload do workspace bị giới hạn.

## Cấu hình đã đặt

| Biến | Giá trị |
| --- | --- |
| `PORT` | Render cấp tự động |
| `ENVIRONMENT` | `production` |
| `REDIS_URL` | Địa chỉ nội bộ của `day14-redis` |
| `AGENT_API_KEY` | Khóa ngẫu nhiên trong Environment của `day14-agent` |
| `RATE_LIMIT_PER_MINUTE` | `10` |
| `MONTHLY_BUDGET_USD` | `10` |
| `LOG_LEVEL` | `INFO` |

[Blueprint Render](06-lab-complete/render.yaml) khai báo cấu hình tương đương. Render CLI đã xác thực Blueprint thành công. Render Free có thể ngủ khi không có request và dữ liệu Redis có thể mất nếu chính service Redis khởi động lại. [Giới hạn gói Free](https://render.com/docs/free)

## Kết quả kiểm tra HTTPS

Đã chạy lại cả bốn request CP6 trên bản Render từ commit `ca40df9`.

| Request | HTTP |
| --- | --- |
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` thiếu API key | 401 |
| `POST /ask` có API key đúng | 200 |

Nạp `AGENT_API_KEY` từ phần Environment của service vào shell trước khi chạy lệnh cuối.

```bash
BASE=https://day14-agent-ewgu.onrender.com
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ask" \
  -H 'Content-Type: application/json' -d '{"question":"What is deployment?"}'
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ask" \
  -H "X-API-Key: $AGENT_API_KEY" -H 'Content-Type: application/json' \
  -d '{"question":"What is deployment?"}'
```

## Minh chứng

- [Ảnh Render Dashboard hiển thị trạng thái Live](screenshots/dashboard.png)
- [Swagger trên URL public](screenshots/running.png)
- [Ảnh kết quả kiểm tra HTTPS](screenshots/test.png)
- [Trang deployment trong Render Dashboard](https://dashboard.render.com/web/srv-dc40fuh5efls73cmvu10/deploys/dep-dc40fv15efls73cmvv5g)
