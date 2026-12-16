# Triển khai và lượt chạy thử E3/E4 ngày 15/12/2026

Sau lượt thử ngoài dưới đây, người dùng đã chấp nhận gói nhãn field TRAIN/DEV
và hoàn tất target fine-tuning. Kết quả mới ở
[TARGET_FIELD_RESULTS.md](TARGET_FIELD_RESULTS.md); các câu chưa target field
fine-tune bên dưới mô tả trạng thái của lượt thử OTA ban đầu.

Đã có extractor PhoBERT thật, ba bộ phân luồng riêng và pipeline khóa cấu
hình → suy luận → prediction/log/manifest → đánh giá. Đã chạy đủ **5 đối chứng**,
mỗi đối chứng tạo 61 prediction. Đây là lượt thử có giới hạn oracle/transfer
được mô tả dưới đây, chưa chứng minh chất lượng nghiệp vụ hay E5.

## Mã nguồn và dữ liệu

- `scripts/task_extraction_model.py`: hai đầu BIO độc lập cho `task_text` và
  `source_actor` để cho phép span chồng nhau. Căn chỉnh underthesea về nguồn,
  không đổi cách đặt dấu; mapping NFC giữ tọa độ của ký tự tổ hợp. Cửa sổ
  chồng lấn giữ phần đuôi, ghép span giao nhau và chọn span dài nhất mỗi trường.
- `scripts/train_task_extractor.py`: huấn luyện thử cục bộ bằng OTA, chỉ nhận
  task/chủ thể chiếu được duy nhất về PDF native. Không dựng text ghép giả để
  thay nguồn; không coi tổ chức OTA là nhãn phòng nội bộ.
- `scripts/task_routing_model.py`: luật, embedding và hybrid theo từng task.
  Embedding dùng mô tả chức năng từ danh mục; hybrid bổ sung từ khóa, hiệu lực,
  loại trừ và yêu cầu người duyệt ở vùng giao thoa theo cấu hình có căn cứ.
- `scripts/run_task_experiments.py`: khóa code/model/config, chỉ truyền các
  trường đầu vào oracle được khai báo; từ chối nguồn thay đổi hoặc ghi đè run.
- `config/task_experiments.json`: hai phương pháp E3, ba phương pháp E4,
  threshold=0,35, margin=0,05, alpha=0,75 và ngày phân luồng 15/12/2026.

Các tham số E4 là **mặc định khai báo trước lượt suy luận, chưa được tối ưu
trên target DEV**. TRAIN/DEV hiện có 272 task máy đề xuất, chưa có review trường
của người; không tự coi chúng là gold hoặc dùng bộ holdout 61 task để huấn luyện.

E3 học task/chủ thể từ OTA; `deadline_raw`, ISO, loại hạn và `deliverable` vẫn
dùng các regex sẵn có của `task_workbench_core.py`. `actor_role` chưa có mô hình,
được trả trống và chịu lỗi khi gold có nội dung. Chưa huấn luyện trên PAP_NER
trong lượt này; trainer PAP_NER riêng không tự trở thành extractor nhiệm vụ.

## Huấn luyện E3 đã chạy thật

Checkpoint:
`results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint/`.

OTA đã được pin trong `data/external/prepared_manifest.json`. Tập ngoài được
chia theo nhóm tài liệu nối bởi hash PDF hoặc cặp OTA trùng hoàn toàn, seed 43;
không chia ngẫu nhiên từng cặp. Có chặn hash nguồn target TEST/holdout; external
test không được mở. Nhóm gần trùng ngoài chưa được người phân xử đầy đủ, nên
không gọi DEV này là benchmark đã kiểm soát toàn bộ gần trùng.

Chọn 128 mẫu TRAIN và 32 DEV; sau căn chỉnh dùng **126 TRAIN/38 tài liệu** và
**32 DEV/7 tài liệu**, tương ứng 165/54 cửa sổ. Hai mẫu TRAIN không căn chỉnh
được bị loại có ghi đếm, không đoán offset. Giữ nguyên mọi ví dụ/cửa sổ/log để
kiểm tra; có thiên lệch chọn mẫu native có span nguyên văn duy nhất.

PhoBERT-base cục bộ, cập nhật 2 tầng cuối và hai đầu BIO, **14.180.358 tham số**;
3 epoch CPU, batch 4, lr=2e-5, max length 192, overlap 24 từ. Checkpoint epoch 3
được chọn bằng loss DEV ngoài nhỏ nhất, 0,6283488831. Đây là loss huấn luyện/
lựa chọn ngoài, **không phải F1 E3 target**. Log thực nằm ở `training_log.jsonl`;
DEV predictions từng epoch và hash artifact ở cùng thư mục run.

Lệnh đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts/train_task_extractor.py --train-examples 128 --dev-examples 32 --epochs 3 --train-layers 2 --threads 4
```

Lượt trước `20261215_132738_ota_pilot_239dd4` được giữ làm lịch sử lỗi căn chỉnh
do tách từ tự đổi dấu. Bản sửa được kiểm tra trên dữ liệu ngoài, huấn luyện và
khóa lại trước khi suy luận target; không chọn giữa hai lượt bằng điểm holdout.

## Khóa cấu hình và artifact suy luận

Lock: `evidence/task_model_implementation/20261215_132723_778700/selection_lock.json`.
SHA-256: `ff243ec7e158ee38d4d02abf64662ee416443c33c56c49ad6e1801df95883aea`.

```powershell
.\.venv\Scripts\python.exe scripts/run_task_experiments.py lock --checkpoint results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint --output evidence/task_model_implementation/20261215_132723_778700/selection_lock.json
```

Các thư mục kết quả ở `results/task_experiments/20261215_133505_locked_v1/`:
`E3_rule`, `E3_phobert_ota`, `E4_rule`, `E4_embedding`, `E4_hybrid`.
Mỗi thư mục có `oracle_inputs.json`, bản lock, `predictions.json`,
`prediction_manifest.json`, `inference.jsonl` và `metrics.json`.
Log gọi CLI predict/evaluate, `completion.json` và `summary.json` nằm ở thư mục cha.

Gold đầu vào là bản approved `20261215_092650_547535_approved` mô tả tại
[TASK_GOLD_E3_E4.md](TASK_GOLD_E3_E4.md). Cả hai thí nghiệm khai báo
`gold_used_for_prediction=true` vì nhận đầu vào oracle, đồng thời
`gold_answer_fields_used=false`; không khai báo giả như suy luận từ tài liệu
thô độc lập với gold.

- **E3:** nhận ID task/tài liệu, quote nguồn đã được chọn và span của quote;
  không nhận chủ thể, hạn, sản phẩm, vai trò hoặc phòng đáp án. Đây là giả định
  mạnh hơn chỉ biết document/task ID: đã biết ranh giới quote nhiệm vụ.
- **E4:** nhận nội dung task gold; không nhận `gold_unit`, nhãn phạm vi,
  quyết định người hoặc căn cứ phòng của chính task. Ngày và danh mục chung
  đến từ lock. Bộ chấm chọn 35 task cấp xã có phòng để tính chỉ số oracle.

Ví dụ cú pháp chạy lại ở thư mục output **mới**, giữ nguyên lock/phương pháp:

```powershell
$taskGoldPath = 'data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1/task_gold_review_v1/exports/20261215_092650_547535_approved'
$taskLockPath = 'evidence/task_model_implementation/20261215_132723_778700/selection_lock.json'
.\.venv\Scripts\python.exe scripts/run_task_experiments.py predict E3 --method phobert_ota --lock $taskLockPath --gold $taskGoldPath --output results/task_experiments/REPRO_NEW/E3_phobert_ota
.\.venv\Scripts\python.exe scripts/evaluate_task_gold.py E3 --gold $taskGoldPath --predictions results/task_experiments/REPRO_NEW/E3_phobert_ota/predictions.json --prediction-manifest results/task_experiments/REPRO_NEW/E3_phobert_ota/prediction_manifest.json --output results/task_experiments/REPRO_NEW/E3_phobert_ota/metrics.json
```

Đổi E3/phobert_ota thành E4/rule, embedding hoặc hybrid cho E4. Không sửa
ngưỡng theo điểm của lượt này rồi mô tả lượt tiếp theo là test độc lập.

## Kết quả E3 oracle trên 61 task

| Chỉ số | Luật | PhoBERT OTA + luật |
|---|---:|---:|
| Task text EM | 100,00% | 0,00% |
| Task text F1 ký tự span | 1,0000 | 0,3661 |
| Chủ thể EM trên tất cả 61 task | 52,46% | 32,79% |
| Chủ thể EM trên 31 task gold có chủ thể | 6,45% | 48,39% |
| Chủ thể F1 ký tự span | 0,2219 | 0,4180 |
| Bản ghi đủ 7 trường EM | 29,51% (18/61) | 0,00% (0/61) |

**Không dùng task text EM=100% của luật để chứng minh khả năng phát hiện/
trích ranh giới nhiệm vụ:** cả 61 `source_text` oracle đều đúng bằng `task_text`
gold; đối chứng này trả lại chính quote đầu vào. PhoBERT học cắt span từ nguồn
nhưng không khớp hoàn toàn trên tập này. Để đánh giá trích ranh giới task không
được cấp sẵn quote, cần giao thức đầu vào context riêng đã khóa và tập đánh giá
phù hợp; không suy điểm hiện tại thành E1/E5.

PhoBERT tốt hơn ở phần chủ thể **có nêu**, nhưng đoán thừa chủ thể ở các trường
gold trống nên EM chung thấp hơn. Cách giải mã lấy span dài nhất và thiếu target
fine-tuning là giới hạn đáng kể; chưa có cơ sở chọn bản này thay mô hình ứng dụng.
Các chỉ số F1 trên là micro theo **ký tự span**, không phải F1 entity/task.

Hạn/sản phẩm dùng chung luật nên kết quả giống nhau: `deadline_raw` EM chung
91,80% nhưng EM trên 7 mẫu có hạn chỉ 28,57%; `deliverable` EM chung 63,93%,
EM trên 6 mẫu có sản phẩm bằng 0. Ba mẫu có `actor_role` chưa được trích đúng.
Không lấy điểm cao do nhiều trường trống làm bằng chứng trích xuất tốt.

## Kết quả E4 oracle trên 35 task có phòng

| Phương pháp | Top-1 | Top-2 xếp hạng | Coverage | Macro-F1 4 lớp có gold | Macro-F1 cả 5 phòng |
|---|---:|---:|---:|---:|---:|
| Luật | 57,14% (20/35) | 77,14% | 60,00% | 0,6554 | 0,5243 |
| Embedding | 22,86% (8/35) | 54,29% | 62,86% | 0,2576 | 0,2061 |
| Hybrid | 60,00% (21/35) | 82,86% | 82,86% | 0,5911 | 0,4729 |

Hybrid hơn luật 1 task Top-1 và có coverage cao hơn, nhưng **macro-F1 thấp
hơn luật**; không kết luận hybrid vượt mọi đối chứng. Từ chối được tính sai
ở Top-1; Top-2 xét danh sách ứng viên kể cả khi hệ thống từ chối chọn một phòng.
Embedding dùng max_seq_length=128 của model MiniLM cục bộ, có thể cắt phần
đuôi nội dung/mô tả chức năng dài; cấu hình đó được khóa cùng model.

35 mẫu có 17 KT, 8 VHXH, 6 HTDTMT, 4 VP; NVTP chưa có mẫu chủ trì. 26 task
ngoài cấp xã được giữ trong inventory nhưng không nằm trong mẫu số Top-k
oracle này. E4 chưa đo lỗi phát hiện/lọc phạm vi hoặc toàn quy trình giao việc.

## Kiểm chứng và bước sau

`evidence/task_model_implementation/20261215_132723_778700/verification.json`
xác nhận: 5 lượt complete × 61 prediction, tính lại metric từ prediction,
mọi trường nguyên văn/span và hash khớp, không lỗi căn chỉnh khi suy luận,
không dùng nhãn target để train. **203 file nguồn/gold/split/model cũ/cấu hình
nghiệp vụ được bảo vệ giữ nguyên hash.** Gold task revision 64 không đổi.

**50 test qua**: 15 model/protocol, 27 gold/evaluation/QC, 8 workbench.
Các lệnh kiểm thử:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_task_models.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p '*task_gold*.py' -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_task_workbench.py -v
```

Đã có pipeline và số đo thật, không cần chạy lại một vòng audit hoặc gán lại
holdout. Muốn cải thiện E3 bằng target fine-tuning cần nhãn trường TRAIN/DEV
được xác nhận từ các đề xuất đã lưu; chưa thể thay bằng unit gold E1/E2 hoặc
tự nâng nhãn máy thành gold. Mọi phát triển sau khi xem lỗi lượt này phải dùng
TRAIN/DEV; đánh giá độc lập tiếp theo cần tập phù hợp mới hoặc công bố rõ là
thăm dò. E5 vẫn 0/24 văn bản xác nhận đủ trang và chưa có pipeline/matching.
