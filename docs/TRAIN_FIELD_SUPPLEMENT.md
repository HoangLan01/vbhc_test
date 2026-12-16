# Lô TRAIN bổ sung ngày 16/12/2026

Người dùng đã train xong bộ bổ sung: run `20261216_023257_3f2ca4` được kiểm
chứng và tái suy luận trên DEV. Kết quả/diagnostic tại
[TARGET_FIELD_SUPPLEMENT_RESULTS.md](TARGET_FIELD_SUPPLEMENT_RESULTS.md).
Đúng 7/29 record DEV, chưa tốt hơn toàn diện; không cần chạy lại lệnh dưới
để kiểm tra run đã hoàn tất.

Đã tạo và **chấp nhận 100 mẫu TRAIN bổ sung theo yêu cầu xác nhận theo lô của
người dùng ngày 16/12/2026**. Bộ ghép hiện có **252 TRAIN + 29 DEV**, giữ nguyên
181 nhãn cũ. TRAIN có 83 mẫu chủ thể, 25 mẫu hạn, 48 mẫu sản phẩm không rỗng.

Yêu cầu mới nhất: “thôi bạn xác nhận luôn 100 mẫu mới đi, xong hết rồi thì đưa
tôi lệnh để tôi train nhé”. Đã giữ 1 review GUI được lưu, chấp nhận 99 đề xuất
còn lại theo yêu cầu ở chat; không giả 99 lượt bấm GUI. Không tuyên bố đây là
100 review chuyên gia/độc lập. Chưa chạy train thay người dùng.

Dataset dùng cho train:
`data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1/`.
Receipt SHA-256: `1f28cf376919b99ea3cf633c586eb97e3d0fdecd29a2bb0247069abb432c73a7`.
Lệnh đã kiểm `--check-data` thành công; lệnh train đầy đủ nằm ở
`approved_fields_v1/train_command.txt`.

State GUI có thể vẫn hiện 1/100 vì đã giữ nguyên tiến độ thao tác thực, không
tự ghi 99 quyết định GUI giả. Căn cứ nghiệm thu là receipt approved riêng ở trên;
không cần quay lại chốt từng mẫu. Các đoạn chờ duyệt dưới đây mô tả giai đoạn
chuẩn bị và cách dùng tool trước yêu cầu xác nhận theo lô mới nhất.

Gói hiện hành:
`data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/`.
Mở `review.html` để xem nguồn, chọn chữ sửa field, giữ/loại task và xuất file sửa.
Fingerprint `packet_manifest.json`:
`fc3dcb144f2cf6cbad3a7132b4ce71c63ab7531cbcde807e31775de44d33199d`.

## Tool desktop để rà/sửa trực tiếp

Đã có giao diện Tk tương tự các tool trước. Nhấp đúp
`Mo_Tool_TRAIN_BoSung.cmd` tại root workspace, hoặc chạy:

```powershell
.\.venv\Scripts\python.exe scripts/review_training_supplement.py
```

Tool mặc định mở đúng gói `20261216_005417_train_supplement_e1145a`, chỉ hiện
100 mẫu mới, đã điền sẵn field. Nhập mã người duyệt thật một lần rồi:

- Chọn chữ ở **NGUỒN CHỮ**, chọn tên trường và bấm **Chọn nguồn → Điền**;
  tab **PDF / bản gốc** cho đối chiếu đúng trang và mở tài liệu gốc.
- **F5**: xác nhận đã rà nguồn/các trường và giữ mẫu, lưu rồi sang mẫu chờ.
  **F8**: loại mẫu rồi sang tiếp. **Ctrl+S** lưu tại chỗ;
  **Ctrl+Enter** lưu và tiếp sau khi tick đã rà. Có thể sửa/duyệt lại mẫu đã lưu.
- Tiến độ tự lưu riêng tại `desktop_review/` trong gói, có lock/backup/audit.
  Đóng rồi mở lại tiếp tục phần còn chờ; phần sửa chưa lưu được nhắc trước khi rời.
- Nếu đã sửa trên HTML, **Nhập bản sửa HTML (nháp)** giữ lại các giá trị sửa;
  không tự coi việc import là đã có người duyệt. Không ghi đè review đã lưu.
- Sau khi chốt đủ 100 mẫu, **Chốt & ghép bộ nhãn** cho xem số giữ/loại rồi tạo
  `approved_fields_v1/`. Nút này không chạy train. 181 nhãn cũ và DEV giữ nguyên;
  reviewer/thời gian/lý do của từng review GUI mới được giữ trong provenance.

Sau khi ghép, lệnh train đúng bản đã sửa nằm ở
`approved_fields_v1/train_command.txt`. Nếu field được chọn từ context ngoài
quote, tool giữ nhãn thật và chọn `--input-mode context` cho lệnh đó, thay vì
cắt field để ép về quote. File `train_after_approval.txt` ở root gói vẫn là
cú pháp dự kiến từ đề xuất ban đầu.

Xem tiến độ mà không mở cửa sổ:

```powershell
.\.venv\Scripts\python.exe scripts/review_training_supplement.py --check
```

Gói HTML/JSON nguồn vẫn được giữ bất biến. Mỗi save chỉ chốt một mẫu người
đang xem; không tự duyệt mẫu khác hoặc tự phê duyệt khi khởi động tool.

Nếu lưu báo cụm chữ bị lặp/không khớp: bôi chọn đúng chữ ở NGUỒN CHỮ,
chọn tên ô rồi bấm Chọn nguồn → Điền trước khi lưu. Bản sửa ngày 16/12 chỉ
rõ ô đang lỗi, phân biệt không có chữ với chữ lặp và giữ nguyên phần đang sửa.
Với vai trò không nêu trong nguồn thì để trống; với task chủ động diễn đạt lại
thì dùng checkbox diễn đạt lại để không gắn span giả. Không tự lấy lần xuất
hiện đầu tiên khi cụm nguồn lặp. Cửa sổ đang mở giữ mã phiên trước; có thể
mở lại bản mới sau khi xử lý và lưu phần sửa hiện tại.

## Dữ liệu và cách chọn

| Số lượng | Đã xác nhận trước | Gợi ý mới | Nếu chấp nhận toàn bộ |
|---|---:|---:|---:|
| TRAIN task | 152 | 100 | 252 |
| DEV task | 29 | 0 | 29 |
| TRAIN có chủ thể | 22 | 61 | 83 |
| TRAIN có hạn | 10 | 15 | 25 |
| TRAIN có sản phẩm | 11 | 37 | 48 |

Các cột mới/ghép dự kiến là thống kê đề xuất, chưa phải gold hoặc kết quả mô
hình. Không hứa F1/EM từ việc tăng số lượng. Giữ 207 unit âm theo đúng scope
task-presence của bản cũ, không biến chúng thành field vắng mặt đã xác nhận.

Script chọn từ 261 đoạn nguồn đủ cue, ngoài 287 unit TRAIN đã gán; bỏ quote
trùng nhãn cũ và loại trùng giữa các mẫu mới. Ưu tiên trường đang ít nhãn theo
số field TRAIN đã có, tối đa 5 mẫu mỗi văn bản. Không chọn bằng điểm/lỗi DEV,
không chuyển tài liệu giữa split. Source ID/hash/family và reservation được
kiểm tra; không đưa TEST/holdout vào lô.

Mỗi mẫu có ID `TASK_FIELDS_TRAIN_...` ổn định theo source segment, raw span,
context và field điền sẵn. `new_train_lineage.json` giữ mapping/lý do ID mới.
Các đoạn thuộc unit âm hoặc unit đã gán được bỏ qua thay vì tự đổi nhãn cũ.
Mọi quote/field đều có chữ nguồn; nhiệm vụ thật, liên kết field và trường trống
vẫn cần người xác nhận. Cú pháp hỗ trợ annotation chưa phải nhãn độc lập.

## File trong gói

- `new_candidates.json`: 100 mẫu mới, trạng thái pending và reviewer trống.
- `candidates.json`: toàn bộ bản ghép dự kiến, chứa nguyên 181 nhãn đã chấp nhận.
- `reused_tasks_approved.json`, `parent_approval_manifest.json`: snapshot bản
  cũ và receipt, giúp kế thừa quyết định mà không giả review lại.
- `new_train_lineage.json`, source snapshots, `summary.json`, manifest/hash.
- `train_after_approval.txt`: lệnh train đã trỏ đúng bản ghép của lô bổ sung.

Bản `_005243_...` trước đó giữ làm lịch sử trình bày; dùng đúng bản
`20261216_005417_train_supplement_e1145a` nêu trên.

## Duyệt phần mới và ghép

Người dùng đã cho phép bổ sung; các nhãn cũ không cần duyệt lại. Với 100 nhãn
mới, [AGENTS.md](../AGENTS.md) dòng 27 yêu cầu “Không tự tạo nhãn gold từ dự
đoán mô hình. Nhãn cần con người xác nhận”. Sau khi người dùng chấp nhận gói
cụ thể hoặc gửi file sửa, nghiệm thu chỉ phần mới bằng:

```powershell
$supplementPacketPath = 'data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a'
.\.venv\Scripts\python.exe scripts/supplement_training_fields.py accept --packet $supplementPacketPath --packet-manifest-sha256 fc3dcb144f2cf6cbad3a7132b4ce71c63ab7531cbcde807e31775de44d33199d --reviewer-id MA_NGUOI_THAT --rationale 'Lý do duyệt các mẫu TRAIN mới' --confirmation 'Xác nhận thật của người dùng cho đúng gói'
```

Thêm `--decisions <file sửa>` khi có chỉnh sửa trong report. File sửa chỉ được
đụng 100 ID mới; sửa nhãn cũ/DEV hoặc thay split/nguồn bị chặn. Receipt ghép
ghi riêng số nhãn kế thừa và số nhãn mới, không giả các lần bấm GUI. Nếu loại
hết mẫu mới thì công cụ không tạo một bộ “bổ sung” thực chất chỉ là bộ cũ.

Bản dùng cho train sẽ ở `$supplementPacketPath/approved_fields_v1/` sau nghiệm
thu, có `tasks_approved.json`, negative units, quyết định review mới, bản nhãn
cũ và `approval_manifest.json`. Loader train hiện có đã được kiểm thử đọc bản
ghép, kiểm source/hash/split và giữ từng record cũ/DEV nguyên vẹn.

## Lệnh train đúng bộ bổ sung, sau nghiệm thu nhãn

Tại root workspace:

```powershell
.\.venv\Scripts\python.exe scripts/finetune_target_fields.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --check-data
.\.venv\Scripts\python.exe scripts/finetune_target_fields_balanced.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --checkpoint results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint --epochs 5 --warmup-epochs 2 --input-mode quote --actor-learning-rate 0.0002 --train-layers 2 --threads 4
```

Đường dẫn `--approved` ở trên trỏ vào bộ ghép mới. Khi chưa có receipt approved,
loader sẽ chặn trước khi tải model/tạo run. Mỗi lượt train sẽ tạo thư mục run
mới, checkpoint cũ được giữ. Việc bổ sung dữ liệu không tự đổi model ứng dụng
hoặc chạy lại holdout. Chưa có kết quả mô hình mới từ lô bổ sung để báo cáo.

Tạo lại một gói mới có version nếu cần:

```powershell
.\.venv\Scripts\python.exe scripts/supplement_training_fields.py prepare --limit 100 --per-document 5
```

## Kiểm chứng

Gói thật đã qua kiểm tra raw span/context/ISO, ID và split; quote của 100 mẫu
đọc được thành 113 cửa sổ bằng tokenizer hiện có. 330 file bảo vệ giữ nguyên
hash, gồm nhãn cũ, DEV, holdout, các model/run và cấu hình hiện hành.

Kiểm thử dữ liệu tổng hợp xác nhận ghép giữ nguyên reviewer/quyết định cũ,
không sửa DEV, không lấy nguồn đã gán, loại quote trùng, chặn nhãn chưa duyệt,
chặn file sửa vượt phạm vi hoặc parent cũ đã đổi. Log và báo cáo tại:
`evidence/train_field_supplement/20261216_005233_084768/`.

Các điểm DEV trước còn giữ ở [TARGET_FIELD_RESULTS.md](TARGET_FIELD_RESULTS.md).
Gói mới dùng cùng kiểu hỗ trợ bằng cue nguồn; kết luận cuối về chất lượng cần
tập field được kiểm tra độc lập, không suy từ số lượng đề xuất được điền.
