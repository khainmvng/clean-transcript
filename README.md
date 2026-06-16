# Clean Transcript

Công cụ làm sạch transcript phỏng vấn UX research cho Zalopay. Upload file `.vtt` từ Microsoft Teams, bật/tắt các rule xử lý, làm sạch bằng LLM (GreenNode AI Platform), rồi tải kết quả về dạng `.md`.

Xử lý tiếng Việt có code-switching Anh-Việt và giọng miền Nam: sửa lỗi ASR, chuẩn hóa brand/số/đơn vị, xóa filler, thêm dấu câu, nhận diện tên người — theo pipeline 9 stage với nguyên tắc **Precision > Recall** (thà bỏ sót còn hơn sửa sai từ đúng).

## Kiến trúc

```
[index.html]  React single-page (CDN, không build)
     │  parse .vtt (pure JS) → ghép rule 9 stage → POST /api/chat
     ▼
[server.py]   Proxy Python stdlib (port 8080, /health)
     │  gắn LLM_API_KEY server-side, chuyển tiếp request
     ▼
[GreenNode AI Platform]  OpenAI-compatible · qwen/qwen3.6-27b
```

Proxy là cần thiết vì endpoint LLM không cho gọi thẳng từ trình duyệt (CORS preflight bị chặn). Key nằm ở server, không lộ ra client.

## Chạy local

Cần Python 3 và một GreenNode API key.

```bash
# Đặt key vào .env (đã gitignore)
echo 'LLM_API_KEY=<greennode-key-của-bạn>' > .env

python3 server.py          # mặc định cổng 8080
# mở http://localhost:8080
```

Đổi cổng: `python3 server.py 8000` hoặc `PORT=8000 python3 server.py`.

## Cách dùng

1. **Tải lên** — kéo-thả file `.vtt` (Teams), xem preview để xác nhận đúng file.
2. **Rule Engine** — 9 toggle (mặc định bật hết) + ô custom rule (ưu tiên cao nhất).
3. **Làm sạch** — bấm nút, transcript dài tự động chunk + hiển thị tiến độ.
4. **Output** — render Markdown, highlight tag (`[INAUDIBLE]`, `[BACKCHANNEL]`, `[POSSIBLE_NAME]`...), block Review Queue riêng. Nút **Copy** / **Tải .md**.

### 9 stage

| # | Stage | Tóm tắt |
|---|-------|---------|
| 0 | Pre-processing | Normalize, detect giọng miền Nam, detect topic |
| 1 | Token Locking | Khóa SĐT, mã GD, timestamp — không sửa |
| 2 | Lỗi ASR nặng | Brand/app, code-switching, giọng miền Nam tầng 1 |
| 3 | Số & Đơn vị | "năm" vs số 5, đơn vị tiền tệ |
| 4 | Filler & Cảm thán | Xóa filler, sửa cảm thán, self-correction |
| 5 | Giọng miền Nam | Fix cặp từ ambiguous, giữ từ địa phương |
| 6 | Câu & Dấu câu | Ranh giới câu, thêm dấu câu |
| 7 | Tên người | Whitelist tên Việt, capitalize đúng chỗ |
| 8 | Context Substitution | Thay từ nhầm theo topic (quay→quê...) |

## Model & hiệu năng

- Model: `qwen/qwen3.6-27b` (đổi ở `index.html`, biến `model`).
- **Tắt thinking mode** (`chat_template_kwargs.enable_thinking=false`) — bật sẽ chậm hàng chục giây/chunk và dễ vượt quota token/ngày.
- Có retry (3 lần) cho lỗi 5xx/429 và giãn nhịp giữa các chunk.

## Subagent

`.claude/agents/transcript-cleaner.md` — subagent Claude Code mang nguyên pipeline làm sạch. Dùng trực tiếp trong Claude Code: chỉ vào file `.vtt`, nó parse + làm sạch + ghi `.md` mà không cần web app.

## Deploy lên GreenNode AgentBase

Đã đóng gói sẵn (`Dockerfile`, port 8080, `GET /health`).

```bash
# build cho amd64 (runtime chạy amd64)
docker build --platform linux/amd64 -t <registry>/clean-transcript:<tag> .
docker push <registry>/clean-transcript:<tag>

# tạo runtime (env-file chỉ chứa LLM_API_KEY; IAM creds do runtime tự inject)
runtime.sh create --name clean-transcript \
  --image <registry>/clean-transcript:<tag> \
  --flavor runtime-s2-general-2x4 \
  --env-file .env.deploy --from-cr --network-mode PUBLIC \
  --min-replicas 1 --max-replicas 1
```

> Endpoint mặc định là PUBLIC không auth — ai có URL đều dùng được và tiêu quota LLM key. Cân nhắc thêm token bảo vệ nếu cần.

## Bảo mật

`.env`, `.env.deploy`, `.greennode.json` đều được `.gitignore` và `.dockerignore` loại trừ — không có secret nào trong repo hay image.
