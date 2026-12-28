# m17_7 plan: AI là dự báo chính (proof of concept)

Ngày 2026-12-28. Quynh quyết định: "mình vẫn muốn chạy ai làm dự báo chính, do đồ án mình hướng theo dạng proof of concept". Plan này thay quy tắc "WSR là luật chính, AI chỉ chạy song song" của m16_7, m16_14 và m17_6 ở những chỗ ghi dưới đây. Code ở `TQanh23/lews-app`, gate ở repo này. Không học lại R7, không chọn lại τ, không chỉnh ngưỡng nào.

**PoC chứng minh gì:** luồng cảm biến → đặc trưng → mô hình AI → mức cảnh báo → tin nhắn chạy được từ đầu tới cuối, và hệ thống vẫn cảnh báo khi AI hỏng. PoC **không** chứng minh AI tốt hơn luật.

## 1. AI nào, ở đâu

| Nút | Dự báo chính | AI trả lời câu gì | Dự phòng |
|---|---|---|---|
| Nút mô phỏng mới `HYD_AI_2025` | R7 (rừng ngẫu nhiên, m14_7) | khả năng mất ổn định trong 24 giờ tới | WSR |
| Nút thật trong máng | Mô hình nhỏ `m17_7_flume_logistic_v1` (chờ Quynh chọn, mục 6) | khả năng sạt trong 2 phút tới | luật nghiêng 0,3° / 20 s |
| Nút bể chứa đang có (`DEMO_I6`, `NOW_*`) | WSR, như cũ | | |

**Vì sao thêm nút mô phỏng mới.** R7 học trên cảm biến ảo của HYDRUS. Chạy thử R7 thật trên 16 nút bể chứa (i = 0–15, GPM 2017): p lớn nhất 0,066, bắt 0/3 lần hỏng (WSR cũng 0/3). Các nút đó ở ngoài miền học của R7, nên cho R7 làm chính ở đó là sai chỗ. Nút mới là đoạn 15/8–13/10/2025 của lần chạy m16_7 (`TT_ROSETTA3_Ks1_B2p_150_ET0_2025`, k = 0): trong miền học, năm 2025 không dùng để học hay chọn τ, và lần chạy đã được chọn từ m16_7 chỉ theo sự thật.

**Vì sao không dùng AI2 làm chính trên máng.** AI2 báo 1–20 s sau khi mở nước ở 7/7 lần và báo 28/62 gói ở lần không sạt (m17_6). AI2 vẫn chạy song song như hiện nay.

## 2. Mô hình máng: số đã biết trước khi viết plan

Script `experiments/live/m17_7/m17_7_flume_model.py`. Đặc trưng, nhãn, cách chấm lấy từ `flume_lr_plan.md` (23/12), không dò siêu tham số. **Thăm dò, n = 8 lần đo**, làm sau khi đã xem dữ liệu. Mỗi lần đo được chấm bởi mô hình học từ 7 lần còn lại:

| Bộ báo | Bắt được (7 lần sạt) | Báo quá sớm hoặc sai (8 lần) | Trung vị báo trước khi bắt được |
|---|---|---|---|
| Logistic 5 đặc trưng | 6 | 2 | 115 s |
| Rừng ngẫu nhiên | 6 | 2 | 131 s |
| Chỉ dùng rung | 5 | 2 | 172 s |
| Luật nghiêng 0,3° / 20 s | 7 | 3 | 123 s |
| Đồng hồ: 90 s sau khi mở nước | 5 | 0 | 112 s |

"Bắt được" = có báo trong khoảng 180 s tới 20 s trước vách sụt. "Báo sai" = báo sớm hơn 180 s, hoặc có báo ở lần không sạt.

Cửa sổ 180 s lấy từ `flume_lr_plan.md`, rộng hơn nhãn học (120 s), nên bảng trên chấm nhẹ hơn câu "sạt trong 2 phút tới". Chấm lại với 120 s (thêm sau góp ý trên PR, không thay bảng chính): số bắt được giữ nguyên, số báo quá sớm hoặc sai là logistic 3, rừng 3, chỉ rung 3, luật 4, đồng hồ 2. Khi viết "2 phút tới" thì phải kèm số 3/8 này.

Đọc bảng này: mô hình **không hơn** luật nghiêng, và ở lần 3, 5, 6, 7 nó báo muộn hơn luật khoảng 10–60 s. Một cái đồng hồ cũng bắt được 5/7, nên dữ liệu chưa tách được "sắp sạt" khỏi "đã tưới được một lúc". Độ ẩm không dùng làm đặc trưng: ở lần đo không tưới 28/12 nó vẫn tăng 41 → 79 %.

Bản khóa: `m17_7_flume_model.json` (chỉ có hệ số, SHA256 `5a0643bebacf8d3c5329299929cdb301307cce91714700190abe359624e30d5a`), học trên cả 8 lần, τ = 0,5. SHA256 đầy đủ của 8 file CSV, các cột và thứ tự đặc trưng nằm ở `m17_7_flume_model_manifest.json`; script kiểm trước khi học.

**Lần đo mới đầu tiên** (kịch bản 2, không tưới, 28/12 14:46, SHA256 `95ca8eb1…`): 56 gói chấm được, p lớn nhất 0,15, không gói nào báo; luật cũng không báo. Bản khóa được tính sau khi file này về và sau khi biết tóm tắt của nó, nhưng file không nằm trong tập học.

**Khóa trước khi có kịch bản 1** (phủ nilon, có tưới, không sạt):
- Dự đoán: khoảng 60 % là mô hình báo sai. Nếu giữ góc đứng yên và chỉ để rung như lúc tưới thật, 4/7 lần cũ đã có gói p ≥ 0,5.
- Cách chấm: có bất kỳ gói nào p ≥ 0,5 là báo sai. Lần có sạt chấm như bảng trên. Luôn báo kèm luật nghiêng và đồng hồ.
- Báo sai thì ghi nhãn `WATER_SHORTCUT` và viết vào báo cáo. Không chỉnh τ, đặc trưng hay hệ số. Muốn học lại thì đó là bản v2, plan mới, và lần đo đã dùng để học không còn là lần kiểm.

## 3. Thiết kế

**Nút mô phỏng**
- Preset `HYD_AI_2025`: gói đầu vào `backend/packs/m17_7/ai_node.parquet`, dựng bằng `m17_7_build_ai_node.py` (8 640 ô 10 phút, 390 ô mất gói). Kênh nghiêng là nhiễu đứng yên, vì HYDRUS không sinh góc nghiêng. Phát lại qua payload v2 như nút khác, 41 ngày đầu phát ngay, nên phần chạy trực tiếp bắt đầu 25/9/2025.
- `rule: "ai"`: hết mỗi giờ, worker tính 21 đặc trưng (`lews.ai.features`, chuỗi thô như khi học) và gọi service `ai` với `source = m14_7_hydrus_imerg`. Kết quả của giờ k dùng cho các ô 6k+5 đến 6k+10.
- Mức: cảm biến không dùng được → `NODE_DEGRADED`; W3 bật → `DANGER`; AI báo (p ≥ τ) → `WARNING`; còn lại → `NORMAL`.
- **Dự phòng:** service AI tắt, chậm quá 2 s, trả lỗi, hoặc trả miền khác `IN_DOMAIN_M14_7` thì các ô của giờ đó dùng WSR. Mỗi ô ghi nguồn dự báo: `AI`, `WSR_FALLBACK` hoặc `WSR`. Ô đã ghi không sửa lại.
- WSR vẫn được tính và lưu ở mọi ô để so sánh. AI không báo mà WSR báo thì mức theo AI, và trang phải hiện chỗ hai bên khác nhau.

**Nút thật**
- `lews/lab/forecast.py`: đọc file hệ số, tính p bằng numpy ngay trong service `lab`. Không cần scikit-learn, không thêm service.
- AI bật cảnh báo khi p ≥ 0,5. Khi chưa có đủ 6 gói trước đó hoặc mất gói trong cửa sổ, gói đó dùng luật nghiêng. Cách giữ, xác nhận và gửi tin của m17_3 giữ nguyên.
- `lab_alert` ghi thêm nguồn (`AI` hoặc `RULE`) và p. Trang hiện cả lúc luật báo mà AI chưa báo.
- `config/lab_node.yaml` có `forecast: ai | rule`; `rule` cho lại đúng m17_3.
- Quy trình đo: bật nút ít nhất 70 s trước khi mở nước. Mô hình lấy 6 gói đầu làm mốc đứng yên; ở lần 6–9 mốc này đã dính vài gói lúc tưới.

**Migration 010** thêm cột, không sửa file migration cũ. Cảnh báo khu vực (LSA) vẫn tách riêng, không đổi.

## 4. Chia PR (mỗi PR không quá 1000 dòng)

| PR | Repo | Nội dung |
|---|---|---|
| 1 | lews-app | R7 là dự báo chính của nút `HYD_AI_2025`, có dự phòng WSR |
| 2 | lews-app | Mô hình máng là dự báo chính của nút thật, có dự phòng luật nghiêng |
| 3 | lews-app | Giao diện, chỉ làm sau khi 4 PR giao diện mới đã merge |
| 4 | lews-system | Script và kết quả gate |

## 5. Gate

| Gate | Điều kiện đạt |
|---|---|
| P1 | SHA256 của R7, của file hệ số máng và của `ai_node.parquet` khớp; p của R7 trên đoạn 60 ngày khi chạy trực tiếp bằng khi chấm một lần, sai số ≤ 1e−12 |
| P2 | Service AI bật suốt: 8 640 ô có đúng 7 659 `NORMAL`, 837 `NODE_DEGRADED`, 144 `WARNING`; lần báo đầu sau 25/9 là 29/9/2025 05:50 UTC |
| P3 | Tắt service AI cả lần chạy: mức bằng WSR từng ô (7 424 / 837 / 379), không ô nào thiếu. Tắt rồi bật lại giữa chừng: chỉ các giờ bị tắt mang `WSR_FALLBACK`, không tin nào gửi hai lần |
| P4 | `DEMO_I6` và `NOW_REPLAY2017`: mức và tin y như trước m17_7 |
| P5 | Phát lại 9 file máng và file 28/12 qua service: p bằng script, sai số ≤ 1e−9; `forecast: rule` cho lại đúng các cảnh báo của m17_3 |
| P6 | Docker: nút AI chạy tới 29/9, tin thử (dry-run) có chữ mô phỏng; dừng `ai` thì hệ thống vẫn chạy; độ trễ từ gói cuối giờ tới lúc ghi mức, trung vị và p95 |
| P7 | Nút thật chạy trực tiếp một lần có tưới (làm chung với A6 của m17_3 và B5 của m17_6) |

P2 và P3 kiểm code trên số đã biết trước (tính thử trên cloud 28/12), không phải bằng chứng mới về AI. Nhãn: `M17_7_PASS` (P1–P7), `M17_7_REPLAY_ONLY` (P1–P6), `M17_7_INCOMPLETE`, `M17_7_FAIL`. Trượt thì ghi số, dừng, báo Quynh.

## 6. Còn chờ Quynh

(A1, 28/12: đã thử kết hợp mô hình nhỏ với AI2 và tăng cường dữ liệu, không biến thể nào hơn mô hình đã khóa; xem `m17_7_plan_amendment_A1.md`.)

Mô hình làm chính trên nút thật: mô hình nhỏ (đề xuất), AI2, hoặc giữ luật. Chọn khác đề xuất thì sửa plan bằng amendment trước PR 2. PR 1 không phụ thuộc câu này.

## 7. Được viết và không được viết trong ĐATN

- **Được:** "Hệ thống dùng AI làm nguồn dự báo chính theo dạng PoC, có luật dự phòng khi AI không dùng được." "Trên đoạn trình diễn, R7 và WSR báo trong cùng một ô 10 phút, 2 giờ trước khi FS của mô hình xuống dưới 1."
- **Được, phải kèm n:** "Mô hình học từ 8 lần đo máng, thử bỏ từng lần, bắt 6/7 lần sạt và báo sớm hoặc sai ở 2/8 lần; luật nghiêng bắt 7/7 và báo sớm hoặc sai ở 3/8 lần."
- **Không:** "AI cảnh báo sớm hơn luật", "AI tốt hơn luật", nêu đợt 29/9 như bằng chứng về hiệu năng của R7, bỏ kết quả của đồng hồ và luật nghiêng khỏi bảng, gọi hệ thống sẵn sàng vận hành.
- Số so sánh chính thức giữa R7 và WSR vẫn là của m14_7 và m14_11.
- Giới hạn phải ghi: sự thật của R7 là FS < 1 trong mô hình; đoạn trình diễn là một nút, một mùa; máng là thí nghiệm trong phòng, có 1 lần không sạt trong tập học và dữ liệu là của Hoàng Khắc Anh Nhật và Quynh.
