# Handoff Brief — Transcript Cleaner Agent
**Dự án:** VTT Transcript Cleaning Tool cho UX Research  
**Người nhận:** Claude (coding session)  
**Ngày:** 2025-01  
**Phiên bản brief:** 1.0

---

## 1. Mục tiêu sản phẩm

Build một **React artifact** (single file `.jsx`) cho phép researcher upload file `.vtt` từ Microsoft Teams, bật/tắt các rule xử lý, thêm custom rule, gọi Anthropic API để làm sạch transcript, và tải kết quả về dạng `.md`.

**Người dùng:** UX Researcher tại Zalopay  
**Use case chính:** Làm sạch transcript phỏng vấn user (tiếng Việt + code-switching tiếng Anh, giọng miền Nam) để phân tích insight.

---

## 2. Stack & Constraints

- **Framework:** React (JSX), single file, default export
- **Styling:** Tailwind utility classes only (no custom CSS, no compiler)
- **API:** `https://api.anthropic.com/v1/messages`, model `claude-sonnet-4-6`, max_tokens `4000`
- **Không dùng:** localStorage, sessionStorage, bất kỳ browser storage API nào
- **State management:** React useState / useReducer only
- **Icons:** Lucide React (`lucide-react@0.383.0`)
- **Không có backend** — toàn bộ chạy client-side, trừ LLM call

---

## 3. Kiến trúc tổng thể

```
[Zone A] VTT Input
      ↓
[Parse Engine]  ← Pure JS, không gọi LLM
      ↓  outputs: [{speaker, start, text}]
[Rule Compiler] ← Ghép snippet từ stages đang ON + custom rules
      ↓  outputs: system prompt string
[LLM Call]      ← fetch Anthropic API
      ↓  outputs: cleaned transcript string
[Zone C] Output render + Download
```

---

## 4. UI Layout — 3 zones theo flow dọc

### Zone A — VTT Input

- **Drop zone** nhận file `.vtt` (click hoặc drag & drop)
- Sau khi load file: hiển thị **preview 5 dòng đầu** của raw text trong một `<pre>` nhỏ để user confirm đúng file
- Nút "Xoá" để reset

### Zone B — Rule Engine (2 cột)

**Cột trái — Default Rules (9 toggles):**

Header row có 2 link: **"Bật tất cả"** | **"Tắt tất cả"**

Mỗi toggle row gồm:
```
[Toggle switch]  [Icon]  [Tên stage ngắn]  [Tooltip "?" icon]
```

Danh sách 9 stages (index 0–8):

| Index | Label | Tooltip mô tả |
|-------|-------|---------------|
| 0 | Pre-processing | Normalize encoding, detect giọng miền Nam, detect topic context |
| 1 | Token Locking | Khóa số điện thoại, mã GD, timestamp — tuyệt đối không sửa |
| 2 | Lỗi ASR nặng | Sửa tên brand/app, code-switching Anh-Việt, giọng miền Nam tầng 1 |
| 3 | Số & Đơn vị | Phân biệt "năm" vs số 5, chuẩn hóa đơn vị tiền tệ |
| 4 | Filler & Cảm thán | Xóa filler words, sửa cảm thán từ detect sai, self-correction |
| 5 | Giọng miền Nam | Context-based fix cặp từ ambiguous, giữ từ địa phương đúng |
| 6 | Câu & Dấu câu | Detect ranh giới câu, thêm dấu câu phù hợp |
| 7 | Tên người | Whitelist tên Việt, capitalize đúng chỗ, session name registry |
| 8 | Context Substitution | Thay từ nhầm theo topic context (quay→quê, etc.) |

**Default state khi load:** Tất cả toggle = ON

**Cột phải — Custom Rules:**

- Label: "Rule tùy chỉnh"
- `<textarea>` tự do, min-height 200px
- Placeholder:
  ```
  Nhập rule bổ sung, mỗi rule một dòng.
  Ví dụ:
  - Chuẩn hóa tên: "Khải Nguyễn" → "Khải"
  - Giữ nguyên từ chuyên ngành pháp lý
  - Gộp câu hỏi của interviewer thành 1 đoạn
  ```
- Note nhỏ bên dưới: *"Custom rules được áp dụng với độ ưu tiên cao nhất, kết hợp với các stages đang bật."*

**Validation:**
- Nếu không có stage nào ON **và** textarea trống → disable nút Run + hiển thị warning: *"Vui lòng bật ít nhất một stage hoặc nhập custom rule."*

### Zone C — Output

- **Header row:** label "Transcript đã làm sạch" + badge trạng thái (Đang xử lý... / Hoàn tất / Lỗi) + nút **Copy** + nút **Tải .md**
- **Render area:** Render Markdown — speaker name in đậm, mỗi turn xuống dòng, tags `[INAUDIBLE]` `[BACKCHANNEL]` highlight màu muted
- **Placeholder khi chưa có output:** text xám *"Transcript sạch sẽ hiển thị ở đây..."*

---

## 5. VTT Parse Engine (Pure JS)

Implement hàm `parseVTT(rawText: string): Segment[]`

```typescript
type Segment = {
  speaker: string;   // tên speaker, hoặc "Speaker A/B" nếu không detect được
  start: string;     // timestamp dạng "MM:SS" để display
  startSec: number;  // timestamp dạng seconds để tính khoảng cách
  text: string;      // nội dung đã strip tags
}
```

**Các bước xử lý:**

**Bước 1 — Parse cue blocks:**
Split theo `\n\n`, với mỗi block:
- Bỏ qua dòng `WEBVTT`, `NOTE`, sequence number (dòng chỉ có số)
- Detect dòng timestamp: chứa `-->`
- Các dòng còn lại là content

**Bước 2 — Extract speaker từ content:**
Teams dùng 2 format, cần handle cả hai:
- Format 1: `<v Tên Người>nội dung</v>` → extract tên từ tag `<v>`
- Format 2: `Tên Người: nội dung` → split theo `: ` đầu tiên
- Nếu không match format nào → speaker = `"Unknown"`

Strip tất cả HTML tags còn lại khỏi text content.

**Bước 3 — Parse timestamp về seconds:**
```javascript
function toSeconds(ts) {
  // Handle: "00:01:23.456" hoặc "01:23.456" hoặc "01:23"
  const parts = ts.split(':').map(parseFloat);
  if (parts.length === 3) return parts[0]*3600 + parts[1]*60 + parts[2];
  if (parts.length === 2) return parts[0]*60 + parts[1];
  return parts[0];
}
```

**Bước 4 — Merge cue liên tiếp (quan trọng):**
Duyệt mảng segments, merge segment hiện tại vào segment trước nếu:
- `currentSegment.speaker === prevSegment.speaker` **VÀ**
- `currentSegment.startSec - prevSegment.startSec < 2.0` (gap < 2 giây)

Sau merge: nối text bằng khoảng trắng.

**Bước 5 — Fallback speaker label:**
Nếu sau parse có speaker = `"Unknown"`, assign `"Speaker A"`, `"Speaker B"`,... theo thứ tự xuất hiện.

**Output format để gửi cho LLM:**
```
[Khải - 06:31]
À đây có chị? Hello em. Có nghe được anh nói không?

[Long - 06:45]
Dạ vâng có ạ.
```

---

## 6. Rule Compiler

Hàm `compileSystemPrompt(activeStages: number[], customRules: string): string`

**Phần 1 — Instruction cứng (luôn có, không phụ thuộc toggle):**
```
Bạn là chuyên gia làm sạch transcript phỏng vấn UX research tiếng Việt.

Nguyên tắc bất biến:
- Precision > Recall: thà bỏ sót lỗi còn hơn sửa sai từ đúng
- Giữ nguyên giọng nói tự nhiên, không chuẩn hóa về văn phong formal
- Không thêm thông tin, không diễn giải, không tóm tắt
- Giữ nguyên cấu trúc [Speaker - Timestamp] của từng turn
- Chỉ trả về transcript đã làm sạch, không có giải thích hay chú thích
```

**Phần 2 — Stage snippets (chỉ inject stage đang ON):**

Định nghĩa `STAGE_SNIPPETS` là object map `stageIndex → snippetText`. Snippet của mỗi stage là bản rút gọn từ bộ rule (xem mục 7 bên dưới).

**Phần 3 — Custom rules (chỉ inject nếu textarea không trống):**
```
--- Custom Rules (ưu tiên cao nhất) ---
{customRules}
```

---

## 7. Stage Snippet Definitions

Đây là nội dung cần hard-code vào `STAGE_SNIPPETS` object trong React component. Mỗi snippet là string template literal.

### Stage 0 — Pre-processing
```
STAGE 0 - PRE-PROCESSING:
- Chuẩn hóa encoding UTF-8, collapse multiple spaces, trim mỗi dòng
- Detect giọng miền Nam: nếu có ≥3 từ trong [hổng, hem, hông, dzậy, tui, ổng, bả, dìa, dzô, nhen, nghen, mắc(đắt)] → bật regional ruleset cho Stage 2 và 5
- Detect topic context theo sliding window 10 câu: [thanh toán/giao dịch | mua sắm online | trải nghiệm app | gia đình/cá nhân | giá cả/tiền]
```

### Stage 1 — Token Locking
```
STAGE 1 - TOKEN LOCKING:
- Tuyệt đối không sửa: số điện thoại (10 số bắt đầu 0), mã giao dịch (≥8 ký tự liên tiếp), OTP (4-6 số sau "mã/OTP/xác nhận"), năm lịch (1900-2099)
- Tuyệt đối không sửa: speaker labels, timestamps, tags [INAUDIBLE], [CROSSTALK]
- Ma trận quyết định: với bất kỳ token nghi ngờ nào, hỏi: có trong vùng locked không? → Có: bỏ qua hoàn toàn
```

### Stage 2 — Lỗi ASR nặng
```
STAGE 2 - LỖI ASR NẶNG:
Brand/App lexicon — replace theo thứ tự ưu tiên:
  1. Zalopay, ZaloPay, zalo pay → Zalopay
  2. Ví điện tử: MoMo → MoMo, VNPay → VNPay, vờ en bây/vi en pay → VNPay
  3. App: Shopee/shoppy/sô pi → Shopee, Grab/grap/gréb → Grab, Traveloka/tra va lô ca → Traveloka
  4. Ngân hàng: Vietcombank/việt cơm băng → Vietcombank
Code-switching (auto-fix): vau chờ → voucher, cát bắt → cashback, căm pen → campaign, lai xờ trim → livestream, ắp đết → update, tốp áp → top-up, rì phăn → refund, ô đờ → order, phờ ri síp → freeship
Code-switching (cần context ±5 token): seo+[giảm/giá/mua/đợt] → sale; linh+[gửi/bấm/click/mở] → link
Giọng miền Nam tầng 1 (nếu IS_SOUTHERN): dìa/dzề/dia/dề → về; dô/dzô/giô → vào; dới/dzới → với; dzậy/dậy/giậy → vậy; mộk → một; tốk → tốt
```

### Stage 3 — Số & Đơn vị
```
STAGE 3 - SỐ & ĐƠN VỊ:
Phân biệt "năm" vs số 5:
  - "5 + năm lịch [1900-2099]" → "năm + số"
  - Cụm cố định: 5 ngoái/nay/sau/trước/học → năm ngoái/nay/sau/trước/học
  - "sinh viên/học sinh/năm học + 5 + [1-6]" → thay 5 bằng "năm" (ngoại lệ: "lớp 5" giữ nguyên)
  - "[một/hai/ba/vài/mấy/nhiều/cả/hơn/khoảng] + 5" (không có đơn vị tiền sau) → "năm"
Đơn vị tiền (chỉ khi context tiền tệ rõ):
  - "1 5 triệu" / "1,5 triệu" → "một triệu rưỡi"
  - rưởi/rưới/rưỡy/ruoi → rưỡi
  - [số] + ka/kê/ke/cê/ca → [số]k
  - Nếu IS_SOUTHERN + context tiền: một cũ/cú/cụ → một củ (1tr); một chay/trái → một chai (1tr); một lịt/lịch → một lít (100k)
```

### Stage 4 — Filler & Cảm thán
```
STAGE 4 - FILLER & CẢM THÁN:
Xóa hoàn toàn khi đứng độc lập đầu/giữa câu, không mang nghĩa: Ờ, Ừ, Ừm, Ý, Í, Thì là, Tức là, Kiểu như là, Kiểu là, Thì
Xóa khi lặp ≥3 lần liên tiếp: "ạ ạ ạ" → "ạ"
Giữ lại: "ạ" cuối câu đơn lẻ; utterance filler của interviewer → tag [BACKCHANNEL]
Sửa cảm thán detect sai: hoa(cuối câu)→ha; ác/ách/ắc(cuối câu)→á; nhà/nia/na(cuối)→nha; thối/thui(cuối)→thôi; chữ(cuối khẳng định)→chứ
Self-correction: "[X]... tức là [Y]" / "không không ý tôi là [Y]" → xóa phần trước, giữ từ Y; từ lặp ≥3 lần liên tiếp → giữ 1
```

### Stage 5 — Giọng miền Nam
```
STAGE 5 - GIỌNG MIỀN NAM (chỉ áp dụng nếu IS_SOUTHERN):
Giữ nguyên, KHÔNG chuẩn hóa: tui, ổng, bả, chỉ, ảnh, tụi, hổng, hem, hông, mắc(đắt), kêu(gọi), biểu(bảo), coi(xem), mần(làm), nhen, nghen, nè
Context-based fix (chỉ khi đủ confident, cả 2 điều kiện phải thỏa):
  - bão+[lớn/mạnh/đến] → thời tiết; bảo+[ai/rằng] → nói
  - nghĩ+[rằng/là/thấy] → suy nghĩ; nghỉ+[ngơi/làm/việc] → nghỉ ngơi
  - sạch+[sẽ/bóng] → tính từ; sạc+[pin/điện] → kỹ thuật
Nếu không đủ confident → giữ nguyên ASR output, không sửa
```

### Stage 6 — Câu & Dấu câu
```
STAGE 6 - CÂU & DẤU CÂU:
Thêm dấu chấm khi kết thúc bằng: rồi, xong, xong rồi, xong xuôi, vậy đó, như vậy, kiểu vậy, ạ (sau ý hoàn chỉnh)
Thêm dấu hỏi khi kết thúc bằng: không?, chưa?, hả?, ha?, phải không?, đúng không?
Thêm dấu phẩy trước: thì, mà, nhưng mà, với lại, nên là, cho nên
"Rồi" đầu mệnh đề mới → tách câu; "Rồi" cuối câu → thêm dấu chấm
Viết hoa chữ đầu câu sau khi xác định ranh giới
Nguyên tắc: nếu không đủ confident → KHÔNG thêm dấu câu (không dấu còn hơn dấu sai)
```

### Stage 7 — Tên người
```
STAGE 7 - TÊN NGƯỜI:
Trigger high-confidence: "tôi/mình/em là [X]", "tên tôi/em là [X]", "anh/chị/em [X] ơi"
Trigger medium (cần whitelist confirm): "anh/chị/em [X]" (không có "ơi"), "gặp/nhờ/hỏi [X]"
Whitelist họ: Nguyễn, Trần, Lê, Phạm, Huỳnh, Hoàng, Phan, Vũ, Võ, Đặng, Bùi, Đỗ, Hồ, Ngô, Dương, Lý
Whitelist tên đơn: Minh, Anh, Hương, Lan, Hà, Linh, Trang, Thảo, Mai, Nga, Hoa, Yến, Châu, Vy, Nhi, Thy, Uyên, Tuấn, Hùng, Đức, Nam, Khoa, Dũng, Phong, Long, Tú, Quân, Hải, Trung, Bình, Khang, Kiên
Tên đơn dễ nhầm: Anh(≠anh đại từ), Hoa(≠hoa danh từ), Nam(≠miền Nam), Bình(≠bình thường) — chỉ capitalize sau trigger rõ ràng
Session registry: sau khi detect tên X → auto-capitalize tất cả lần xuất hiện tiếp theo
Không match whitelist → tag [POSSIBLE_NAME: X]
```

### Stage 8 — Context Substitution
```
STAGE 8 - CONTEXT SUBSTITUTION:
Topic "gia đình/cá nhân": quay → quê (khi context "về nhà/về quê"); bigram check: "về quay" bất thường → sửa; "đi quay phim" tự nhiên → giữ
Topic "thanh toán": các từ nhầm đã xử lý ở Stage 2 (balance, crash...)
Chỉ sửa khi bigram kết quả tự nhiên hơn rõ ràng. Nếu cả hai đều tự nhiên → giữ nguyên ASR
```

### Stage 9 — Final QA
```
STAGE 9 - FINAL QA & TAGGING:
Đảm bảo các tags chuẩn: [INAUDIBLE] = không nghe được; [CS_TERM] = từ tiếng Anh bị drop; [CROSSTALK] = nhiều người nói cùng lúc; [INCOMPLETE] = câu bị ngắt; [BACKCHANNEL] = phản hồi lắng nghe của interviewer; [POSSIBLE_NAME: X] = có thể là tên; [POSSIBLE: X] = gợi ý cần review
Tổng hợp tất cả vị trí được flag thành block "--- REVIEW QUEUE ---" ở cuối output
```

---

## 8. LLM Call Implementation

```javascript
async function callLLM(parsedText, systemPrompt) {
  const response = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: "claude-sonnet-4-6",
      max_tokens: 4000,
      system: systemPrompt,
      messages: [{
        role: "user",
        content: `Đây là transcript thô đã parse từ VTT:\n\n---\n${parsedText}\n---\n\nÁp dụng các rule trên và trả về transcript đã làm sạch. Chỉ trả về transcript, không giải thích.`
      }]
    })
  });
  const data = await response.json();
  return data.content?.map(b => b.text || "").join("") || "";
}
```

**Chunking khi transcript dài:**
- Estimate tokens: `charCount / 4`
- Nếu > 5000 tokens → chunk transcript theo speaker turns, mỗi chunk ~3000 tokens
- Gọi LLM tuần tự cho từng chunk (không parallel để tránh rate limit)
- Hiển thị progress: `"Đang xử lý phần 2/4..."`
- Ghép kết quả theo thứ tự

---

## 9. Download Implementation

```javascript
function downloadMarkdown(content, filename) {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename || `transcript_cleaned_${Date.now()}.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
```

Filename format: `transcript_cleaned_YYYYMMDD_HHMMSS.md`

---

## 10. State Schema

```javascript
const [vttRaw, setVttRaw] = useState("");           // raw file content
const [vttPreview, setVttPreview] = useState("");   // 5 dòng đầu để display
const [parsedSegments, setParsedSegments] = useState([]);
const [activeStages, setActiveStages] = useState([0,1,2,3,4,5,6,7,8]); // all ON
const [customRules, setCustomRules] = useState("");
const [output, setOutput] = useState("");
const [status, setStatus] = useState("idle"); // "idle" | "processing" | "done" | "error"
const [progress, setProgress] = useState({ current: 0, total: 0 });
const [errorMsg, setErrorMsg] = useState("");
```

---

## 11. Render Output — Markdown Highlights

Khi render output, apply các transform sau trước khi display:

- `**[Tên Speaker]:**` → wrap trong `<strong>` với màu primary
- `[INAUDIBLE]` → badge đỏ nhạt
- `[BACKCHANNEL]` → badge xám nhạt, italic
- `[POSSIBLE_NAME: X]` → badge vàng
- `[POSSIBLE: X]` → badge cam nhạt
- `--- REVIEW QUEUE ---` trở xuống → render trong box riêng màu vàng nhạt với icon cảnh báo

---

## 12. Error Handling

| Scenario | Behavior |
|---|---|
| File không phải VTT / sai format | Toast error: "File không đúng định dạng WEBVTT" |
| Parse ra 0 segments | Toast error: "Không tìm thấy nội dung transcript" |
| Không có stage ON + custom trống | Disable nút Run, hiển thị warning inline |
| LLM API error (4xx/5xx) | Hiển thị error message từ API response |
| LLM timeout / network error | "Lỗi kết nối. Vui lòng thử lại." + giữ nguyên output cũ |
| Chunk thất bại ở chunk N | Giữ output các chunk trước, thông báo "Xử lý bị gián đoạn tại phần N" |

---

## 13. Acceptance Criteria

- [ ] Upload file `.vtt` thực từ Teams → parse đúng speaker và nội dung
- [ ] Toggle từng stage ON/OFF → system prompt thay đổi tương ứng
- [ ] "Bật tất cả" / "Tắt tất cả" hoạt động đúng
- [ ] Custom rules được inject vào prompt khi có nội dung
- [ ] Nút Run disabled khi không có stage ON và custom trống
- [ ] Gọi LLM thành công → render output đúng format Markdown
- [ ] Tags highlight đúng màu trong output
- [ ] Nút "Tải .md" trigger download file đúng content
- [ ] Nút "Copy" copy toàn bộ output vào clipboard
- [ ] Transcript > 5000 tokens estimate → tự động chunk + hiển thị progress
- [ ] Không crash khi VTT sai format — hiển thị error rõ ràng

---

## 14. File References

Bộ rule đầy đủ (không rút gọn) đã có trong file: `zalopay_transcript_cleaning_pipeline.md`  
→ Dùng để đối chiếu khi cần expand snippet của bất kỳ stage nào.

Transcript mẫu để test: `transcript_cleaned_v2.docx` (đã có sẵn)  
→ Chạy thử với VTT tương ứng để verify parse engine.

---

*End of brief — đủ thông tin để implement toàn bộ từ đầu.*
