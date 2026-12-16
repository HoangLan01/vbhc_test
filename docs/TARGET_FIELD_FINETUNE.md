# Gói nhãn trường TRAIN/DEV và fine-tune tiếp từ checkpoint OTA

Theo yêu cầu ngày 15/12/2026, đã chuẩn bị gói field điền sẵn và đường huấn luyện
tiếp từ extractor đang có. **Người dùng đã xem và chấp nhận nguyên gói** với
xác nhận “Tôi đã xem và chấp nhận nguyên gói để fine-tune”. Đã tạo bản
`approved_fields_v1/` riêng, reviewer `user_in_conversation`, và hoàn tất run
`results/target_field_finetune_v2/20261215_144301_34be37/` (quote profile v3,
5 epoch, chọn epoch 5). **PhoBERT thuần chưa vượt luật**. Số đo, ablation và
giới hạn ở [TARGET_FIELD_RESULTS.md](TARGET_FIELD_RESULTS.md); không dùng
gợi ý máy làm prediction hoặc trình bày DEV là test độc lập.

## Gói đã được xem và xác nhận

`data/annotations/task_field_packets/20261215_141505_review_2737eb/review.html`

Fingerprint `packet_manifest.json`:
`7c83d8a647e66d2a32f16c397c3ff55f9b385fe61c0e48954a8c8967e64437e1`.

Gói có **181 đề xuất task: 152 TRAIN và 29 DEV**:

- Giữ nguyên 162 task ID của lô cũ, từ 116 unit dương đã gán.
- Bổ sung 19 đề xuất từ source segment chưa gán trong các văn bản DEV đã khóa.
  ID mới, mapping và lý do nằm ở `additional_dev_lineage.json`; không đổi ID,
  nhãn hoặc split cũ. Các task bổ sung chưa được xác nhận là nhiệm vụ đúng.
- Giữ riêng 110 đề xuất mâu thuẫn với nhãn unit âm, không đưa vào lô task.
- Tái dùng 207 unit âm với **chỉ nhãn không có task**. Không suy nhãn chủ thể/
  hạn/sản phẩm vắng mặt từ nhãn unit: các loss trường đó được mask `-100`.

DEV cũ chỉ có 10 task đề xuất và không điền được chủ thể/sản phẩm; không đủ
để chọn model cho các trường này. Đợt bổ sung lấy tối đa 3 source segment mỗi
văn bản DEV, ngoài các unit đã gán, ưu tiên cue chủ thể/sản phẩm/hạn theo quy
tắc nguồn. Đây là lấy mẫu bổ sung phục vụ phát triển trường, **có thiên lệch
chọn cue**, chưa đại diện phân bố tự nhiên hoặc một tập kiểm thử độc lập mới.
Không dùng lỗi/điểm holdout để chuyển tài liệu hoặc thay split.

| Trường đang được điền | TRAIN | DEV |
|---|---:|---:|
| Chủ thể | 22 | 14 |
| Vai trò | 7 | 1 |
| Hạn nguyên văn | 10 | 9 |
| Sản phẩm | 11 | 11 |

Sau xác nhận nguyên gói, các số này là support của bản nhãn được người chấp
nhận theo lô. Vai trò DEV mới có một mẫu không rỗng, nên đánh giá vai trò còn
rất ít dữ liệu. Không hứa chất lượng cao hoặc suy kết quả kiểm thử từ thống kê nhãn.

## Cách xem/sửa mà không nhập lại từ đầu

Mở `review.html` cục bộ. Có bộ lọc TRAIN/DEV, tìm ID/chữ và bộ lọc chủ thể bất
đồng giữa PhoBERT với luật. Mỗi task có context nguồn, trường đã điền và phương
án chủ thể PhoBERT riêng để đối chiếu; phương án model không tự thay căn cứ
chủ thể trực tiếp từ cú pháp nguồn.

1. Mở context, bôi chữ, chọn trường rồi **Chọn chữ nguồn → Điền**. Span raw được
   lưu đúng vị trí đã chọn, kể cả khi chữ xuất hiện nhiều lần hoặc qua nhiều block.
2. Dùng **Xóa trường** khi đã kiểm tra nguồn không nêu; chọn **Loại khỏi lô**
   nếu đó không phải task thích hợp. Nhãn trường trống trước xác nhận chỉ là
   chưa trích được, chưa phải gold “không nêu”.
3. Nếu có sửa, xác nhận đã rà toàn gói rồi tải `target_field_review_decisions.json`;
   file này có thể dùng khi nghiệm thu. Dữ liệu chỉ xử lý trong browser cục bộ,
   CSP chặn kết nối mạng; report không gửi nguồn ra API.
4. Nếu đã xem và đồng ý nguyên gói, có thể xác nhận gói theo fingerprint trong
   hội thoại để nghiệm thu theo lô, không cần bấm 181 lần. Việc phê duyệt ghi
   đúng là xác nhận theo lô, không giả các lần người bấm GUI riêng lẻ.

Tách/gộp task hoặc thay cấu trúc phức tạp: sửa trong workbench nguồn có lineage
và tạo gói revision mới. Nếu workbench nguồn đã đổi sau khi lập gói, công cụ từ
chối gói cũ để giữ quyết định mới của người. Không sửa trực tiếp JSON/CSV của
gói đã đóng fingerprint; dùng file sửa hoặc phiên bản mới.

`candidates.json`, `negative_units.json`, `source_state.json`, source snapshots,
`excluded_conflicts.csv`, thống kê, mã tạo gói và manifest đều nằm trong thư mục
gói. Hai gói trước còn giữ làm lịch sử; dùng đúng bản `_review_2737eb` ở trên.

## Nghiệm thu nhãn và gate huấn luyện

[AGENTS.md](../AGENTS.md) dòng 27 yêu cầu “Không tự tạo nhãn gold từ dự đoán mô
hình. Nhãn cần con người xác nhận”. Bước xác nhận nhãn cụ thể đã được người dùng
hoàn tất; không hỏi lại phê duyệt huấn luyện. Lệnh nghiệm thu đã chạy với reviewer
`user_in_conversation` và nguyên văn xác nhận trên. Cú pháp tham khảo:

```powershell
$targetPacketPath = 'data/annotations/task_field_packets/20261215_141505_review_2737eb'
.\.venv\Scripts\python.exe scripts/target_field_packet.py accept --packet $targetPacketPath --packet-manifest-sha256 7c83d8a647e66d2a32f16c397c3ff55f9b385fe61c0e48954a8c8967e64437e1 --reviewer-id MA_NGUOI_THAT --rationale 'Lý do nghiệm thu task/trường/trường vắng mặt' --confirmation 'Căn cứ xác nhận thật cho đúng gói này'
```

Nếu có file sửa, thêm `--decisions <đường dẫn file sửa>`. Công cụ đối chiếu
fingerprint, ID, raw span, ngày/loại hạn, nguồn, split và scope; không nhận sửa
ID/split/nguồn qua file sửa. Nghiệm thu tạo `approved_fields_v1/` riêng với
`tasks_approved.json`, negative units, review decisions và `approval_manifest.json`;
gói máy, state cũ và unit gold giữ nguyên.

Sau đó mới kiểm tra và train:

```powershell
.\.venv\Scripts\python.exe scripts/finetune_target_fields.py --approved "$targetPacketPath/approved_fields_v1" --check-data
.\.venv\Scripts\python.exe scripts/finetune_target_fields_balanced.py --approved "$targetPacketPath/approved_fields_v1" --checkpoint results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint --epochs 5 --warmup-epochs 2 --input-mode quote --actor-learning-rate 0.0002 --train-layers 2 --threads 4
```

Trainer chặn trước tải model/tạo run khi nhãn chưa approved; chặn tiếp nếu
TRAIN hoặc DEV không có mẫu dương cho một trong ba trường chủ thể/hạn/sản phẩm.
Thống kê “đã có gợi ý” không vượt được gate approval. Không chạy tiếp bằng
machine labels rồi gọi đó là target fine-tuning có gold.

## Thay đổi model để học đúng nhiệm vụ này

- Kế thừa encoder và hai đầu task/chủ thể **đúng trọng số checkpoint OTA**;
  không khởi tạo lại từ PhoBERT-base hoặc classifier E1/E2.
- Thêm hai đầu BIO hạn/sản phẩm, head có/không có trường và head vai trò.
  Focus embedding chỉ rõ quote/task đang xét trong context nhiều block để
  liên kết trường về đúng task. Mặc định cập nhật 2 tầng cuối cùng các head/focus.
- Giữ quote oracle làm nội dung nhiệm vụ ở đầu ra, không cắt mất nội dung như
  bản thử cũ. Task BIO là auxiliary; không tính việc trả lại quote đã được cấp
  sẵn là thành tích phát hiện/trích ranh giới task. Không coi giao thức là E5.
- Lịch cuối dùng focal loss, LR riêng, warm-up head và lấy mẫu có field dương;
  presence/role cân bằng bằng thống kê **TRAIN** có chặn trọng số. Chọn ngưỡng
  từng trường trên DEV trong grid 0,10/0,20/0,35/0,50/0,65/0,80.
- Chọn checkpoint bằng trung bình điểm trường: 1/2 F1 ký tự span + 1/4 EM trên
  mẫu gold có nội dung + 1/4 độ đúng vắng mặt. Không để hàng loạt trường trống
  làm EM chung trông tốt. Log thêm EM vai trò và EM bản ghi oracle riêng.
- Dùng cửa sổ chồng lấn, giữ phần đuôi và raw offsets. 165 task căn chỉnh bằng
  underthesea; 16 task có chữ/định dạng PDF không khớp dùng từ nguyên văn tách
  theo khoảng trắng, có ghi mode. Không sửa nguồn, đoán span hoặc bỏ task im lặng.

Chưa thay model nghiệp vụ, E4 hay cấu hình ứng dụng. Chưa chạy lại holdout 61 task;
mọi cải tiến sau khi đã xem lỗi bộ đó cần đánh giá độc lập phù hợp mới hoặc ghi
rõ là thăm dò. Bộ gold E3/E4 revision 64 và các kết quả cũ giữ nguyên.

## Kiểm chứng đã thực hiện

- 181 record có field/span/context hợp lệ; preflight encoding thành **452 cửa
  sổ**, không còn task bị lỗi căn chỉnh.
- Nạp checkpoint OTA thật và kiểm tra hai head cũ được giữ nguyên; forward
  bằng token tổng hợp xác nhận output span/presence/role hữu hạn. Đây là kiểm
  tương thích, không phải huấn luyện target hoặc điểm nghiên cứu.
- Kiểm thử trọn một epoch fine-tune/chọn DEV/lưu checkpoint trên model nhỏ và
  dữ liệu tổng hợp trong thư mục tạm. Các kiểm thử chặn candidate/holdout/split
  và sửa span sai đều qua. Không dùng kết quả fixture làm bằng chứng chất lượng.
- **43 test liên quan qua**: 21 gói/model/trainer/guard mới, 2 đối chiếu DEV,
  5 lô đề xuất cũ, 15 extractor/routing/protocol cũ. JavaScript report qua kiểm tra cú pháp Node;
  chưa thực hiện screenshot visual QA trên browser.
- **274 file được bảo vệ giữ nguyên hash**, gồm lô nhãn cũ, gold/split, checkpoint,
  các run E3/E4 trước và cấu hình nghiệp vụ.

Chứng cứ: `evidence/target_fields/20261215_140451_380996/` gồm
`encoding_preflight.json`, `checkpoint_compatibility.json`, `verification.json`
và hash trước/sau. Nhãn đã được chấp nhận và fine-tune hoàn tất; xem
[TARGET_FIELD_RESULTS.md](TARGET_FIELD_RESULTS.md) để phân biệt kết quả neural,
baseline luật và các giới hạn DEV/annotation assistance.
