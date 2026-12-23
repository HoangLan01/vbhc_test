# Tiến độ xác nhận đến 16/11/2026

## Thử nối pipeline vào app ngày 17/12/2026

Đã commit/push bản nghiên cứu `e018559` lên main (368 test và frontend build
đạt trước commit). Tích hợp thử ở nhánh `feat/research-pipeline-app`, thay đổi
mới để người dùng xem, chưa commit/push. Adapter riêng `research_runtime.py`
dùng detector hiện có + structured_span_v2 + routing hybrid có ánh xạ phòng
nghiệp vụ; giữ nguyên code/hash lượt E5, nhãn/model/split và guard holdout.
Launcher `Mo_App_Pipeline_Moi.cmd` dùng cổng8766/DB thử riêng ngoài Git.
Toàn bộ376 test,frontend build và smoke HTTP model thật đạt; smoke đi
đến nghiệm thu sau trả bổ sung, prediction gốc được giữ.94 source hash E5 và
artifact cũ khớp. Chưa visual QA vì browser host unavailable. Xem
`docs/RESEARCH_PIPELINE_APP.md`. Không coi smoke là số đo chất lượng mới.

## Đã có E5 tự động theo yêu cầu người dùng ngày17/12/2026

Không cần339 review thủ công. Scorer tự động source IoU≥0,5 vàtoken F1≥0,5
trong cùng tài liệu, Hungarian1-1, giữ đủ85 gold/330 prediction. Detection
TP41/FP289/FN44, P12,42/R48,24/F1 19,76%; strict7 trường+phòng đúng5,
strict F1 2,41%.30 test E5 qua; hash/inventory kiểm lại,29 file gốc giữ nguyên.
Không tạo human-review/coverage giả, không TRAIN thêm. Kết quả thăm dò trên
reference đã rà, coverage semantic còn chưa chứng nhận đầy đủ; protocol
định nghĩa sau prediction. `docs/E5_AUTOMATIC_RESULTS.md` ghi đầy đủ giới hạn.

## Phòng đã chốt, E5 pipeline/matching đã chạy ngày17/12/2026

Người dùng chấp nhận đúng gói23 phòng: KT8/HTDTMT12/VP3, receipt theo lô
riêng, không giả GUI. Reference mới116 task,85 cấp xã đủ phòng (KT32,
HTDTMT28,VHXH16,VP7,NVTP2),31 ngoài. Mọi fields/ID/phòng cũ giữ nguyên.
Raw pipeline complete `results/e5_pipeline/20261217_frozen_v1`:24 PDF,
110 trang,OCR15,1.342 segment,2.088 pieces,330 prediction.94 source hash,
6 artifact khớp; hậu kiểm freshtext khớp1.342 snapshot.29 file gốc không đổi.
Matching mới76 cặp đề xuất,9/254 gold/output chưa ghép,339 hàng đủ inventory.
Tool matching desktop đã mở;23 test E5 và27 hồi quy gold qua. Chưa chốt
matching/coverage trong tool, chưa có metric E5 thật; không auto-confirm.
`docs/E5_PIPELINE_MATCHING.md` có đường dẫn/lệnh/phạm vi đầy đủ.

## Review ngoại lệ E5 đã xong ngày17/12/2026

79/79 người dùng đã lưu, giữ55/loại24, META01, revision80.50 task cấp xã,
5 ngoài;27 phòng đã chốt,23 pending.80 audit và80 backup kiểm khớp, nguồn/
gói/config hợp lệ,29 file gốc không đổi.61 task cũ giữ nguyên;61+55 không
trùng text hoặc chồng quote. Chưa phát hành gold ghép116, chưa E5/full110
semantic coverage. Preview luật cho23 phòng lưu riêng, không tự chốt.
`docs/E5_COVERAGE_REVIEW_RESULTS.md` ghi đủ số đếm/giới hạn; không rà lại79.

## Desktop review E5 đã mở ngày16/12/2026

Đã thay launcher HTML bằng tool desktop rà79 ngoại lệ: nguồn/PDF, sửa trường,
chọn span, phạm vi0/1, giữ/loại, phòng tùy chọn, lưu/resume/lock/backup/audit.
9 test qua, có GUI/PDF fixture và kiểm ảnh/DPI; cửa sổ gói thật đã mở.
Review state riêng ở `desktop_review/`, ban đầu0/79. Không thao tác xác nhận
thật thay người dùng; không sửa61 gold/task state cũ hoặc tự chốt độ phủ.

## Đã tạo gói ngoại lệ E5 ngày16/12/2026

Gói `e5_coverage_packets/20261216_source_review_v1` có79 đề xuất:40 cấp xã,
14 cần chốt phạm vi,19 ngoài cấp xã,6 ranh giới ủy quyền/giấy mời. Tất cả
pending; giữ61 task cũ và29 hash nguồn/gold/state theo dõi.4 test packet qua.
Mở `Mo_Goi_Ra_DoPhu_E5.cmd`; xem `docs/E5_COVERAGE_PACKET.md`.
Chưa phê duyệt nhãn mới, chưa semantic coverage đầy đủ110 trang/chưa E5.
UI nghiệp vụ đã có RoutingAdvice/API gợi ý/chọn phòng riêng task; runtime
vẫn model cũ+embedding, chưa nối structured checkpoint hoặc visual QA mới.

## Audit độ phủ E5 bước đầu ngày16/12/2026

24 nguồn PDF/110 trang đúng hash. Đã xem ảnh15 trang gắn cờ:7 khôngsegment
là trắng/số trang,8 trang scan đã có OCR snapshot. Chưa rà semantic toàn110.
Phát hiện kế hoạch399 có giao việc ở trang4–5 nhưng gold approved61 task
không có task nào của tài liệu này. Lưu2 ví dụ đề xuất có span riêng, pending,
không thêm gold hoặc tạo xác nhận con người.29 file theo dõi không đổi.
E5 còn bị chặn bởi độ phủ nhãn, không chỉ checkbox trang. Xem
`docs/E5_COVERAGE_AUDIT.md`; người dùng chỉ chạy TRAIN, Codex lo bước máy khác.

## Đã kiểm chứng structured run e47578 ngày16/12/2026

Run `target_field_structured_v2/20261216_141901_e47578` complete5 epoch,
chọn epoch3, tái suy luận khớp prediction/metric. Cùng252 TRAIN/29 DEV.
DEV field score0,5339 so với v1=0,5114; record9/29 so với5/29. FP actor
6→2, product3→0; product EM0/11→1/11. Nhưng F1 actor0,3922→0,2163,
hạn0,8571→0,7757. TRAIN EM actor44→31/83, hạn19→10/25, product25→18/48;
role11→0/26. Bản mới bảo thủ hơn, bỏ sót nhiều hơn; chưa tốt hơn toàn diện.
33 source/25 artifact hashes khớp,3.245 file theo dõi không đổi. Xem
`docs/TARGET_FIELD_STRUCTURED_RESULTS.md`. Không train thêm/đổi model ứng dụng.

## Đã chuẩn bị structured_span_v2 theo yêu cầu người dùng ngày16/12/2026

`target_field_structured.py` thêm cross entropy trên toàn bộ span-vs-null,
cùng hàm điểm decoder, bỏ consistency max-token và positive presence weight,
shuffle TRAIN không replacement. Gold bị cắt ngang cửa sổ/multiple/too-long
giữ BIO, không ép thành gold single-span. Không thay nhãn hoặc dùng holdout.
44 test qua và check-data thật252 TRAIN/29 DEV đạt; **chưa train bản mới**.
Người dùng tự train theo `docs/TARGET_FIELD_STRUCTURED.md`, run riêng
`results/target_field_structured_v2`; chưa có bằng chứng cải thiện.

## Đã kiểm chứng run boundary người dùng train ngày 16/12/2026

Run `target_field_boundary_v1/20261216_134815_511213` complete 5 epoch,
chọn epoch3 theo tiêu chí field score giữ nguyên. Tái suy luận cùng29 DEV
khớp kết quả đã lưu. Điểm field 0,5114 so với BIO cũ0,4393; F1 span
chủ thể/hạn/sản phẩm=0,3922/0,8571/0,1979, đều tăng. Nhưng record đúng
5/29 so với7/29 cũ, sản phẩm EM không rỗng vẫn0/11; chưa tốt hơn toàn diện.
TRAIN fit EM không rỗng đã tăng: actor8/83→44/83, hạn11/25→19/25,
sản phẩm19/48→25/48. DEV sản phẩm9/11 lấy thiếu cụm;6 FP actor/3 FP sản phẩm
trên gold trống.32 source/24 artifact hashes hợp lệ,3.243 file bảo vệ không đổi.
Giữ model nghiệp vụ/nhãn/holdout, chưa train thêm. Xem
`docs/TARGET_FIELD_BOUNDARY_RESULTS.md` và evidence `20261216_511213`.

## Đã triển khai thử nghiệm head/presence/decoder ngày 16/12/2026

`target_field_boundary.py` thêm residual BIO/head biên, presence token pool,
loss biên/consistency và decoder B I* so với all-O có presence chung.
Trainer bật bằng `--architecture boundary_joint_v1`, run riêng;
comparison tự đọc architecture. Mặc định BIO cũ giữ hành vi cũ.

Kiểm thử tổng hợp đã qua cả gradient, source span, mask unknown và một epoch
trainer/checkpoint. `--check-data` thật đạt 252 TRAIN/29 DEV. Chưa train
phiên bản mới trên dữ liệu thật, chưa có metric hoặc bằng chứng cải thiện;
giữ lựa chọn người dùng tự train. Hướng dẫn: `docs/TARGET_FIELD_BOUNDARY.md`.

> **BẢNG TRẠNG THÁI, KHÔNG PHẢI KẾT QUẢ THỰC NGHIỆM.** Mọi số liệu về dữ liệu người dùng phải kiểm chứng lại trên workspace của người dùng trước khi trích dẫn.

## Đã kiểm chứng run người dùng train trên bộ bổ sung ngày 16/12/2026

Run `results/target_field_finetune_v2/20261216_023257_3f2ca4/` complete 5 epoch,
252 TRAIN/29 DEV, chọn epoch 3. Đúng dataset approved; 23 artifact hash khớp,
tái suy luận khớp metric, 349 file bảo vệ không đổi. DEV giống từng record
của run trước. Record đúng 7/29 so với 6/29, nhưng field score 0,4393 thấp
hơn 0,4478; F1 hạn/sản phẩm giảm. Không kết luận cải thiện toàn diện.

DEV EM không rỗng: actor1/14, hạn6/9, sản phẩm0/11. TRAIN diagnostic cũng yếu:
actor8/83, hạn11/25, sản phẩm19/48. Presence gate lọc nhiều BIO dương; bỏ gate
thử trên cache khiến record đúng giảm còn2/29 do đoán thừa. Không áp thay đổi,
không train thêm, không chạy holdout hoặc đổi model ứng dụng.
Xem `docs/TARGET_FIELD_SUPPLEMENT_RESULTS.md` và
`evidence/target_field_run_checks/20261216_025245_3f2ca4/verification.json`.

## TRAIN bổ sung đã được chấp nhận theo yêu cầu người dùng ngày 16/12/2026

Người dùng yêu cầu “thôi bạn xác nhận luôn 100 mẫu mới đi, xong hết rồi thì
đưa tôi lệnh để tôi train nhé”. Đã chấp nhận 100 mẫu theo lô, giữ 1 review GUI
đã lưu (fields không đổi) và ghi 99 đề xuất còn lại là user-requested batch
acceptance, không tạo review GUI giả hoặc tuyên bố kiểm tra độc lập.

Dataset `task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1/`
đã có: 252 TRAIN/29 DEV, TRAIN field dương chủ thể83/hạn25/sản phẩm48/role26.
181 nhãn cũ và mọi record DEV giữ nguyên. `--check-data` thành công. Receipt
SHA `1f28cf376919b99ea3cf633c586eb97e3d0fdecd29a2bb0247069abb432c73a7`.
Lệnh đúng tại `approved_fields_v1/train_command.txt`. Chưa chạy train thay user.
Snapshot, audit và bằng chứng tại `evidence/train_field_supplement_acceptance/`.
GUI còn 1/100 là tiến độ thao tác thật được giữ nguyên; không suy chưa approved.

## Tool desktop review TRAIN bổ sung ngày 16/12/2026

Theo yêu cầu làm tool đơn giản, đã có `review_training_supplement.py` và
`supplement_review_core.py`, launcher `Mo_Tool_TRAIN_BoSung.cmd`. Mặc định
mở đúng lô `_005417_train_supplement_e1145a`, chỉ 100 mẫu mới. Nguồn/PDF,
trường điền sẵn, chọn span, F5 giữ/F8 loại, save/resume, lock/backup/audit.
Không chốt nhãn thật thay người dùng. 181 nhãn cũ/DEV được tái dùng nguyên.

GUI chỉ cho chốt/ghép sau khi đã lưu review đủ mẫu; receipt ghi từng reviewer
GUI và người nghiệm thu, không giả review theo lô. Lệnh train cuối nằm trong
`approved_fields_v1/train_command.txt`, tự dùng context nếu field ngoài quote.
Đã kiểm fixture GUI cả PDF/Unicode, save-next/exclude/resume/final merge.
Máy chưa chốt mẫu thật; tiến độ thật đọc `review_training_supplement.py --check`.

## Đã tạo lô TRAIN field bổ sung ngày 16/12/2026

Theo yêu cầu “vậy bổ sung thôi bro”, đã tạo 100 đề xuất TRAIN mới từ 41 văn bản
TRAIN, gói `task_field_packets/20261216_005417_train_supplement_e1145a/`.
Kế thừa nguyên 181 nhãn đã approved; DEV 29 task giữ nguyên. Nếu chấp nhận đủ
100 mẫu sẽ có 252 TRAIN/29 DEV, field dương TRAIN dự kiến chủ thể83/hạn25/
sản phẩm48 (trước22/10/11). Đây là đề xuất chờ người duyệt, chưa tự gold/train.

Tool `supplement_training_fields.py` tạo gói và nghiệm thu chỉ mẫu mới, giữ
reviewer/decision cũ, chặn sửa DEV/split/ID/nguồn. Gói có `review.html` chỉ hiện
100 mẫu và `train_after_approval.txt` trỏ đúng approved bộ ghép, không trỏ bộ
181 cũ. Xem `docs/TRAIN_FIELD_SUPPLEMENT.md` cho fingerprint/lệnh/trạng thái.
330 file bảo vệ không đổi hash; span/encoding thật đã kiểm tra. Chưa train lô này.
Người dùng chọn “Tôi sẽ xem/sửa 100 mẫu mới trước”; chưa xác nhận các nhãn mới,
không tự nghiệm thu/ghép hoặc chạy train trong lúc người đang xem.

## Đã hoàn thành fine-tune field target và đối chiếu DEV ngày 15/12/2026

Người dùng đã chấp nhận nguyên gói 181 field/task; `approved_fields_v1/` riêng
ở `task_field_packets/20261215_141505_review_2737eb/`. Không hỏi lại hoặc suy
chưa duyệt chỉ vì GUI nguồn vẫn machine_suggested được giữ nguyên.

Run complete: `results/target_field_finetune_v2/20261215_144301_34be37/`, quote
profile v3, 5 epoch CPU, 317 cửa sổ, chọn epoch 5 bằng field score DEV.
152 TRAIN/29 DEV, field dương TRAIN chỉ 22 chủ thể/10 hạn/11 sản phẩm. Đã tái
suy luận và tính lại metric, literal/span/ISO và source/model hashes hợp lệ.

DEV cùng quote oracle: luật cũ 7/29 record, OTA+luật 1/29, neural target 6/29,
neural+cú pháp nguồn 23/29, cú pháp nguồn không neural 27/29. **Neural target
chưa vượt luật**; điểm cao của cú pháp nguồn có bias vì cùng luật đã hỗ trợ
annotation được người chấp nhận. Không trình bày như test độc lập hoặc so
trực tiếp với 0/61 holdout. Neural: hạn đúng 6/9 mẫu có hạn; chủ thể 0/14 và
sản phẩm 0/11 EM không rỗng, còn yếu.

43 test qua, 274 file bảo vệ không đổi. Không thay model ứng dụng, gold/split,
E4 hoặc đo lại holdout; chưa E5. Xem `docs/TARGET_FIELD_RESULTS.md` và
`evidence/target_fields/20261215_140451_380996/verification.json`.
Các mục đang train/chờ xác nhận dưới đây là lịch sử trước khi hoàn tất.

## Gói field đã được người dùng xác nhận và đang fine-tune ngày 15/12/2026

Lịch đầu `20261215_142418_e7c749` đã dừng có chủ đích sau 2 epoch: cả ba trường
đều trả trống trên DEV dù loss giảm. Log/checkpoint được giữ, không phát hành
completion cho lượt này. Đã chuyển sang lịch head warm-up/LR riêng/focal loss
`results/target_field_finetune_v2/20261215_143543_347e16/`, 2 epoch warm-up +
3 epoch cập nhật encoder. Nhãn approved và holdout giữ nguyên; không hỏi lại
xác nhận. Chỉ dùng DEV để xử lý xu hướng all-O/trả trống.

Người dùng xác nhận “Tôi đã xem và chấp nhận nguyên gói để fine-tune” cho
gói `_review_2737eb` fingerprint `7c83d8a647e6...`. Đã tạo `approved_fields_v1/`
riêng; 152 TRAIN/29 DEV, reviewer `user_in_conversation`, xác nhận theo lô,
không giả các lần bấm GUI. Run `results/target_field_finetune/20261215_142418_e7c749/`
đã bắt đầu 5 epoch CPU, 562 cửa sổ, resume checkpoint OTA. Không hỏi lại xác
nhận gói/huấn luyện. Chỉ báo kết quả khi `completion.json` complete và đã
kiểm chứng; các mục pending phía dưới là trạng thái trước khi người xác nhận.

## Đã chuẩn bị gói nhãn field TRAIN/DEV và trainer tiếp nối ngày 15/12/2026

Gói pending tại `data/annotations/task_field_packets/20261215_141505_review_2737eb/`:
181 đề xuất (152 TRAIN/29 DEV), tái dùng 162 ID cũ và thêm 19 đề xuất có mapping
từ nguồn DEV chưa gán, giữ split. 207 unit âm chỉ tái dùng nhãn task-presence;
110 đề xuất mâu thuẫn giữ riêng. Gợi ý chủ thể TRAIN/DEV=22/14, hạn=10/9,
sản phẩm=11/11; các con số chưa phải gold. HTML cho xem/chọn nguồn/sửa và xuất
quyết định; có nghiệm thu theo lô sau xác nhận đúng fingerprint.

Đã bổ sung `target_field_packet.py`, rules/report, `target_field_model.py` và
`finetune_target_fields.py`: kế thừa checkpoint OTA, thêm hạn/sản phẩm/presence/
role/focus, chọn cutoff/checkpoint bằng DEV. Giữ quote oracle, không nhận nhãn
máy để train. Đã kiểm warm-start thật và epoch tổng hợp; **chưa target fine-tune**.
Đang chờ người dùng xác nhận/sửa gói cụ thể theo AGENTS.md dòng 27.
Xem `docs/TARGET_FIELD_FINETUNE.md` cho fingerprint, lệnh và giới hạn.

## Đã triển khai và chạy thử E3/E4 ngày 15/12/2026

Đã có `task_extraction_model.py`, `train_task_extractor.py`,
`task_routing_model.py`, `run_task_experiments.py` và cấu hình khóa phương pháp.
PhoBERT hai đầu BIO task/chủ thể được train thật 2 tầng cuối trên 126 cặp OTA
TRAIN/32 DEV (38/7 tài liệu), 3 epoch CPU; chọn epoch 3 bằng external DEV loss.
Hạn/sản phẩm dùng luật; actor_role chưa học. Chưa dùng target field TRAIN/DEV
(272 task hiện vẫn là đề xuất máy), không đưa holdout vào train.

Run `results/task_experiments/20261215_133505_locked_v1/` có đủ 5 đối chứng,
mỗi bản 61 prediction/log/manifest/metric. E4 n=35: luật Top-1=20/35,
embedding=8/35, hybrid=21/35; macro-F1 4 lớp tương ứng 0,6554/0,2576/0,5911.
Hybrid không vượt luật ở mọi chỉ số. E3 PhoBERT record EM=0/61; chủ thể
EM trên 31 mẫu có nêu=48,39%, nhưng EM chung thấp do đoán thừa trường trống.
Task text EM=100% của luật là trả lại quote oracle đã bằng task_text gold,
không được dùng làm bằng chứng phát hiện/trích ranh giới nhiệm vụ.

Đã tính lại metric và kiểm span/hash, 203 file bảo vệ không đổi, 50 test qua.
Giữ gold revision 64, các run/model cũ và cấu hình ứng dụng; không tự đưa
extractor thử nghiệm vào nghiệp vụ. Xem `docs/E3_E4_EXPERIMENTS.md` cho code,
checkpoint, lock, các mẫu số và giới hạn oracle/transfer. E5 vẫn 0/24.
Các câu chưa có prediction/điểm E3/E4 bên dưới là trạng thái trước lượt này.

## Gold E3/E4 đã nghiệm thu theo gói QC ngày 15/12/2026

Người dùng xác nhận rõ “áp gói QC này để hoàn thiện gold E3/E4 nhé bro”.
Đã áp đúng gói `20261215_084516_434214_complete_qc`, khóa fingerprint và
snapshot trước sửa; state revision 63 → 64 trong một giao dịch theo lô,
reviewer `user_in_conversation`, không giả các lần bấm GUI hay review phòng mới.

Gold riêng tại `holdout_labels_v1/task_gold_review_v1/exports/20261215_092650_547535_approved/`
trong lô refresh `20261207_074912_493f94d5`: **61 task chuẩn, 2 alias**;
35 assigned, 26 outside_scope; KT 17, VHXH 8, HTDTMT 6, VP 4, NVTP 0 chủ trì.
Sửa trường có span cho 15 task, QC=0, pending=0; mọi quyết định phòng gốc giữ
nguyên. Nhãn unit/A/B/gold E1/E2, split, model, run cũ và nghiệp vụ không đổi.
Đã kiểm chứng 103 file bảo vệ, 64 audit/backup và loader approved thật;
27 kiểm thử liên quan qua. Không cần xác nhận lại gói hay gán lại task.

Manifest export `approved=true` là căn cứ nghiệm thu phiên bản; cờ draft
`gold_approved=false` kế thừa trong progress workbench không phủ nhận export.
Báo cáo tại `evidence/task_gold_qc_acceptances/20261215_092649_060359_accepted/verification.json`.
Xem `docs/TASK_GOLD_E3_E4.md` cho đường dẫn, hash, mapping và giới hạn.
Chưa tạo điểm E3/E4; E5 vẫn thiếu độ phủ PDF 0/24 và prediction/matching thật.
Mục QC chưa approved bên dưới là lịch sử trước lần chấp nhận này.

## Kiểm tra sau khi người dùng báo rà task xong ngày 15/12/2026

State task review revision 63, SHA-256
`2fe35f6694b14b70e30eb65dd42122a699cd5255a3bc100e6db1d3c9d8adc699`:
63/63 task đã có field review/routing review, 1.342 unit chốt inventory,
37 assigned và 26 outside_scope; reviewer META01, routing_as_of=15/12/2026.
Phòng chủ trì: KT 18, VHXH 9, HTDTMT 6, VP 4; chưa có NVTP chủ trì trong lô
này (có vai trò phối hợp). Không tự thêm mẫu hoặc đổi phòng để cân bằng lớp.

Đã xác minh 63 cặp audit/backup/hash và mọi span/căn cứ/hiệu lực phòng; 73
file nguồn/gold/config/model được bảo vệ giữ nguyên. Chưa có approved export.
QC nguồn phát hiện **21 cờ**, không đồng nghĩa 21 task khác nhau: 2 nhóm
trùng hoàn toàn; 9 chủ thể trống dù quote nêu rõ; 2 chủ thể lấy thừa chỉ dẫn;
4 thời hạn và 4 sản phẩm còn trống. Hai gợi ý chủ thể lỗi từ helper cũ đã
được sửa bộ sinh gợi ý; không tự sửa dữ liệu người đã lưu.

Báo cáo cuối và gói đề xuất có span ở
`evidence/task_gold_review_checks/20261215_084516_434214_complete_qc/`:
`review.html`, `quality_issues.json`, `correction_proposals.json`,
`tasks_qc_candidate.csv`, `verification.json`. Đề xuất giữ ID chuẩn + alias
cho 2 cặp trùng, còn 61 record ứng viên; gộp sửa trường vào 15 task chuẩn.
Phòng chủ trì/phối hợp, nhãn unit và dữ liệu gốc chưa bị thay đổi. Gói này
chưa được người xác nhận, không tự coi là gold. Bản check trước chỉ 6 cờ là
bước kiểm tra sơ bộ; báo cáo complete_qc ở trên là bản kết luận mới nhất.

Tool đã có chế độ **Chỉ các mục QC cần xử lý**, nút điền đề xuất trường có
span (chưa chốt), gộp bản trùng chỉ khi cùng quyết định phòng và người duyệt
xác nhận; giữ canonical/alias/audit. Khóa gold bị chặn khi còn cờ QC. Không
yêu cầu gán lại toàn bộ task. PDF coverage vẫn 0/24, E5 chưa đủ điều kiện.

## Tool review task/phòng E3–E5 ngày 15/12/2026

Theo yêu cầu làm tool gán và phân phòng cho dễ, đã có
`scripts/review_task_gold.py` + `task_gold_core.py`: nguồn/PDF, trường và
chủ trì/phối hợp trong cùng màn hình; chốt chung một giao dịch; gợi ý có
căn cứ, abstain/ngoài cấp xã; tách/gộp task qua nhiều unit cùng tài liệu có
lineage; khóa gold E3/E4 phiên bản riêng và gate độ phủ E5. Giữ nguyên unit
gold, A/B, model, split, run cũ và DB nghiệp vụ.

Phiên thật `holdout_labels_v1/task_gold_review_v1/` đã tạo từ gói đã duyệt:
62 task, tái dùng 11 review trường, điền 10 hint nguyên văn có span. Ban đầu
revision=0, fields_reviewed=11, routing_reviewed=0, pending_tasks=62,
documents_checked=0/24. 1.281 unit âm tái dùng; 61 unit có task chờ chốt
danh mục theo luồng task. Đây không phải nhãn đoạn đã mất hoặc phải gán lại.
Ngày phân luồng mặc định 15/12/2026 là tham số review theo cơ cấu hiệu lực
01/12/2026, người dùng sửa/xác nhận; không giả là ngày phân công lịch sử.

`scripts/evaluate_task_gold.py` chấm E3 oracle, E4 oracle có coverage và E5
ghép cặp 1-1 đủ FP/FN, chặn thiếu gold approved/prediction manifest/log hoặc
thiếu độ phủ, không dùng oracle như E5. Chưa tạo task/routing gold hoặc điểm
E3–E5 thật thay người. Xem `docs/HOLDOUT_WORKBENCH.md` để thao tác và định
dạng artifact. Chứng cứ khởi tạo:
`evidence/task_gold_review_setup/20261215_033824_309355/verification.json`.

## Người dùng xác nhận hiệu lực chung 5 phòng ngày 15/12/2026

Người dùng yêu cầu rõ: “hiệu lực lấy chung như của phòng Văn hóa xã hội nhé”.
Đã đặt valid_from=2026-12-01 cho KT/NVTP/HTDTMT/VP/VHXH, ghi provenance theo
xác nhận hội thoại cho 4 phòng cũ; VHXH giữ căn cứ Điều 4 trang 9 QĐ 1870.
Không tự tạo số quyết định hoặc ngày ban hành của 4 bản nguồn còn thiếu.

`config/units.json` đã có đủ 5 đơn vị, policy
UNIT_FUNCTIONS_USER_CONFIRMED_20261215_V3, confirmed=true, catalog_complete=true,
confirmed_by=user_in_conversation. `units_DRAFT_REVIEW.json` là bản tương thích
cùng cấu hình đã xác nhận để phiên mới dùng đúng mốc; tên file không có nghĩa
vẫn thiếu xác nhận. Xác nhận nội dung 4 bản ngày 09/12 và hash cả 5 nguồn
được giữ nguyên. Sao lưu trước/sau và chứng cứ tại
`evidence/unit_catalog_confirmations/20261215_030635_668331/confirmation_receipt.json`.

Đã xác minh cả hai cấu hình và thử ranh giới ngày trên mẫu tổng hợp: trước
01/12 không có ứng viên từ danh mục này, từ 01/12 gợi ý đúng nhóm chức năng
trong fixture. Vùng phối hợp/loại trừ và người xác nhận từng nhiệm vụ vẫn
được giữ. Không sửa snapshot phiên cũ, DB nghiệp vụ, gold, model hoặc số đo.
Các đoạn ghi còn chờ ngày hiệu lực ở dưới là trạng thái trước xác nhận này;
không được hỏi lại hoặc giữ danh mục ở chế độ dự thảo chỉ vì thiếu ngày.

## Đủ nguồn 5 phòng và tinh chỉnh phạm vi phân luồng ngày 15/12/2026

Người dùng bổ sung `data/reference/unit_functions/1870. QĐ CNNV phòng VHXH.signed.pdf`
và yêu cầu đọc, tinh chỉnh/bổ sung. Đã đọc native text 9 trang, xem các trang
render và đối chiếu trực quan số/ngày ở trang 1, hiệu lực ở Điều 4 trang 9:
QĐ 1870/QĐ-UBND ngày 16/11/2026, hiệu lực 01/12/2026. SHA-256 nguồn:
`8363f4fb2958304bd42c2d18799e728a59ed002818502e5915950602bf15c205`.

Đã cập nhật `config/units_DRAFT_REVIEW.json` thành V2: đủ KT/NVTP/HTDTMT/VP/VHXH,
`catalog_complete=true`, `confirmed=false`. VHXH có metadata hiệu lực lấy từ
nguồn và 3 nhóm giáo dục, văn hóa/thể thao/du lịch/thông tin, y tế/dân số/bảo
trợ xã hội; căn cứ điều/mục và trang. Nội dung 4 bản cũ đã được người dùng
xác nhận ngày 09/12 được giữ nguyên xác nhận/hash. Không yêu cầu bổ sung lại
VHXH hoặc 4 tài liệu đã có. Bốn phòng cũ còn thiếu metadata ban hành/hiệu lực;
không tự áp ngày 01/12 của VHXH cho chúng và không sửa `config/units.json`.

Lõi gợi ý bổ sung bằng chứng nhóm chức năng, bỏ khớp từ quá rộng, phần loại
trừ và yêu cầu rà phối hợp: BHYT khác BHXH; giáo dục pháp luật khác giáo dục
nhà trường; thông tin đối ngoại khác đối ngoại chung; việc số hóa/thống kê
theo ngành không mặc định KT. Nhân sự, ngân sách/xây dựng trường, ATTP và
các nghiệp vụ chuyên ngành giao thoa yêu cầu người chốt chủ trì/phối hợp.
Loại trừ cai nghiện/quản lý sau cai nghiện của VHXH theo Điều 1.1c; không
gán bừa sang phòng khác. Desktop/web tham khảo hiển thị các căn cứ mới,
không còn thông báo cố định “thiếu Văn hóa – Xã hội”.

Các snapshot phiên cũ, nguồn gốc, gold/split/model và kết quả E1/E2 giữ
nguyên; không dùng holdout đã mở để tối ưu phân luồng hoặc tạo routing gold.
Các quy tắc mới chỉ kiểm thử chức năng trên mẫu tổng hợp, chưa là đo E4.
Chi tiết cách dùng và phạm vi tại `docs/TASK_WORKBENCH.md`.

## Đánh giá holdout mới hoàn tất ngày 15/12/2026

Người dùng yêu cầu “ok chạy đi” sau khi chốt đánh giá E1/E2 bằng checkpoint
TRAIN 287, epoch 3, 2 tầng encoder cuối, max length 128, Underthesea và
ngưỡng task/commune cố định 0,5. Không fine-tune, đổi ngưỡng, đổi model ứng
dụng hoặc sửa nhãn sau khi xem kết quả. Thêm luồng riêng
`scripts/evaluate_refresh_holdout.py`, giữ nguyên script/run TEST cũ.

Run đã hoàn tất: `results/refresh_holdout/20261215_020705_950f57a3/`.
Khóa lựa chọn: `evidence/refresh_holdout_evaluation/selection_lock.json`.
Holdout 1.342 unit/24 văn bản/19 nhóm; kiểm tra không giao tài liệu/nhóm/hash
file gốc với TRAIN/DEV/TEST cũ, mapping và gold approved khớp nguồn.

| Chỉ số | n | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 phát hiện nhiệm vụ unit | 1.342 | 51 | 199 | 10 | 1.082 | 0,2040 | 0,8361 | 0,3280 |
| E2 oracle, unit nhiệm vụ gold | 61 | 34 | 27 | 0 | 0 | 0,5574 | 1,0000 | 0,7158 |
| Phát hiện unit nhiệm vụ cấp xã sau hai bước | 1.342 | 29 | 221 | 5 | 1.087 | 0,1160 | 0,8529 | 0,2042 |

E1 có nhiều báo nhầm. E2 dự đoán cả 61 nhiệm vụ gold là cấp xã, nhận nhầm
toàn bộ 27 nhiệm vụ ngoài phạm vi: specificity=0, balanced accuracy=0,5.
F1 E2 không chứng minh khả năng lọc ngoài phạm vi; chỉ số sau hai bước
không phải E3/E4/E5. Có 231 unit lỗi (hợp E1 và E2 oracle) trong 20 văn bản.

Đã tính lại độc lập từng số từ 1.342 prediction và xác minh toàn bộ hash
đầu ra, 69 nguồn/model/mã và 12 file của kết quả TEST/cấu hình cũ. Chứng cứ:
`evidence/refresh_holdout_evaluation/20261215_020705_950f57a3/verification.json`,
kèm `per_document_metrics.csv`. 7 test mới + 4 test TEST cũ qua, dữ liệu test
là fixture tổng hợp riêng. Prediction/error không chép toàn văn nguồn.

Nhãn là A/B độc lập rồi đối soát có trợ giúp máy và người nghiệm thu; không
mô tả chúng như vòng gán hoàn toàn không có hỗ trợ máy. Độ phủ trang PDF,
task và routing chưa approved, chưa có E3–E5. Holdout này nay đã dùng đánh
giá: không tối ưu theo lỗi rồi báo lại như một lần kiểm thử độc lập mới.
Các cờ model_run/evaluation_run=false trong manifest lịch sử không bị sửa;
trạng thái đánh giá hiện tại lấy từ run và completion.json riêng ở trên.

## Đã nghiệm thu nhãn unit holdout ngày 15/12/2026

Người dùng xác nhận rõ: “đồng ý dùng gói này để khóa nhãn cấp đoạn”. Đã
nghiệm thu đúng gói `review_packets/20261211_083721_562941/` bằng
`accept_unit_labels`, dùng mã META01 đã có trong 11 quyết định người của
cùng luồng. Không hỏi lại phê duyệt gói hoặc buộc bấm lại 31 mục máy đề xuất.

Bản riêng đã khóa tại:
`data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1/holdout_adjudication_v1/review_packets/20261211_083721_562941/accepted_unit_labels/`.
`units_approved.csv`: 1.342 unit/24 văn bản, 0/0=1.281, 1/0=27, 1/1=34,
mọi hàng approved_by=META01 và label_status=approved. SHA-256:
`a2a91f1230f48abf3e081be0fb70e5959bfa675ceff4659f3ba971c1173e4139`.
`approval_manifest.json` khóa hash gói/CSV, lý do xác nhận qua hội thoại và
phạm vi UNIT_LABELS_ONLY. Bằng chứng kiểm tra tại
`evidence/holdout_unit_acceptances/20261215_015553_145588/verification.json`.

Đã so mọi hàng với candidate: giữ ID, nguồn, mapping, nhãn và provenance,
chỉ bổ sung trạng thái nghiệm thu; 72 file bảo vệ giữ nguyên hash. A/B,
candidate, state/audit GUI, TRAIN/gold/split cũ không bị sửa. State GUI vẫn
revision 19/11 quyết định là đúng vì nghiệm thu theo gói tạo bản riêng.

Chỉ nhãn cấp unit được nghiệm thu. Task/field/routing và xác nhận đủ trang
PDF vẫn chưa approved; chưa chạy huấn luyện hay đánh giá E1–E5 mới. Giao
thức là A/B độc lập rồi đối soát có trợ giúp máy và con người nghiệm thu,
không được mô tả 31 đề xuất máy là nhãn người gán độc lập ban đầu.

## Gói đối soát máy hỗ trợ ngày 11/12/2026

Người dùng thấy bấm đối soát chậm và yêu cầu triển khai nốt. State đối soát
revision 19 có 11 quyết định META01, được giữ nguyên. Đã đọc nguồn/ngữ cảnh,
đề xuất 31 mục còn lại và xuất gói
`holdout_adjudication_v1/review_packets/20261211_083721_562941/` bằng
`scripts/prepare_holdout_review_packet.py`: 1.342 unit/62 task candidate,
42 hàng review (11 người + 31 máy), 10 gợi ý trường nguyên văn có span.
18 mục có cờ lựa chọn quy tắc/ngữ cảnh; 6 đoạn PCCC thuật lại chức năng/
phân công được đề xuất âm theo quy tắc không coi thuật lại là giao việc mới.
Chờ người xác nhận lựa chọn và nội dung gói, chưa tự biến thành gold.

Không sửa state GUI hoặc A/B, không giả mã reviewer cho nhãn máy. Đã có
luồng nghiệm thu gói một lần cho **nhãn unit**, xuất phiên bản approved riêng
sau xác nhận rõ gói; task/field/routing/độ phủ PDF vẫn chưa được approved.
Ghi đúng giao thức A/B độc lập rồi AI-assisted adjudication, không dùng gói
đề xuất làm prediction tính điểm hoặc coi đồng thuận máy là nhãn độc lập.

## B hoàn tất và màn hình đối soát holdout ngày 10/12/2026

B đã đủ 1.342 unit/48 task reviewed_draft (26 cấp xã, 22 ngoài cấp xã),
QC chung 258 keep. State revision 2803 khớp audit/hash; A 1.342 unit/60 task
và cấu trúc/QC giữ nguyên so với snapshot A. Có một before_write không có
committed ở revision 1969; lần thử lại cùng unit đã commit thành công, hai
backup đều khớp before hash. Không suy nguyên nhân hoặc sửa nhật ký.

Snapshot B và báo cáo tại
`evidence/holdout_annotation_snapshots/annotatorB_20261210_134327_963163/`.
40 unit bất đồng nhãn trong 9 văn bản (37 task presence, 3 commune scope),
thêm 2 unit cùng nhãn nhưng khác task count/thời hạn. 72 unit dương hợp A/B
cần rà trường; chủ thể/sản phẩm vẫn trống, A/B đều chưa xác nhận đủ trang PDF.

Đã thêm `scripts/adjudicate_holdout.py` và `holdout_adjudication_core.py`:
màn hình nguồn/PDF + A/B + bản sửa điền sẵn, nạp cả bên A/B, sửa/tách/gộp/
loại task có lineage; quyết định riêng draft có reviewer/lý do, backup/audit,
hash nguồn, gate trường trống và độ phủ. Không sửa A/B hoặc tự duyệt gold.
Các số đã chốt phải đọc bằng `adjudicate_holdout.py --check`; việc tạo tool
và phiên không phải người dùng đã phân xử 42 mục. Xem `HOLDOUT_WORKBENCH.md`.

## Nội dung chức năng 4 phòng đã được người dùng xác nhận ngày 09/12/2026

Người dùng làm rõ các bản chính thức có nội dung như 4 tài liệu đã cung cấp.
Đã ghi xác nhận nguồn hội thoại, 4 mã đơn vị và hash tài liệu cụ thể trong
`function_content_confirmation` của `units_DRAFT_REVIEW.json`. Tái dùng nội
dung này cho nghiên cứu; không yêu cầu gửi lại hoặc tiếp tục coi nội dung
4 phòng chưa được người dùng xác nhận. Chỉ còn thiếu Văn hóa – Xã hội về độ
phủ danh mục. Xác nhận này không tự cung cấp số quyết định/ngày hiệu lực;
không suy các metadata đó hoặc sửa bản nguồn. Cờ cấu hình tổng thể vẫn chờ
hoàn thiện danh mục, không tự coi đã có gold phân luồng hay kết quả E4.

## Đính chính độ sẵn có tài liệu phòng ngày 09/12/2026

Người dùng xác nhận chỉ còn thiếu Phòng Văn hóa – Xã hội. Đối chiếu trực
tiếp `units_DRAFT_REVIEW.json`: 4 tài liệu Kinh tế, Nội vụ – Tư pháp, Hạ tầng
– Đô thị và Môi trường, Văn phòng HĐND và UBND đều tồn tại, khớp SHA-256 đã
lưu. Không yêu cầu cung cấp hoặc nhập lại bốn tài liệu này. Cần tái dùng
chúng và bổ sung Văn hóa – Xã hội để hoàn thiện độ phủ danh mục 5 đơn vị.

`units.json` chính thức còn trống là trạng thái chưa áp dụng/xác nhận cấu
hình, không có nghĩa người dùng chưa cung cấp danh mục/tài liệu. Bốn bản
đang ở cấu hình dự thảo, confirmed/catalog_complete=false và valid_from
chưa có; khi chốt E4 cần ghi đúng căn cứ/hiệu lực được xác nhận, không tự
điền ngày hoặc tự biến bản dự thảo thành văn bản đã ban hành.

## Người A hoàn tất unit/task holdout ngày 09/12/2026

Người dùng báo xong chương trình holdout A. Kiểm tra state/audit/nguồn:
1.342/1.342 unit hoàn tất, 258 QC đều keep, 60 task reviewed_draft của META01
trong 59 unit dương (một unit có hai task). Unit labels: 0/0=1.283, 1/0=29,
1/1=30; task scope: 29 ngoài cấp xã, 31 cấp xã. Quan hệ unit/task labels và
mọi trích dẫn có span đều khớp nguồn; không tự sửa quyết định người.

Export A `human_workbench_v1/exports/20261209_145037_557230_A/` khớp hash
state hiện hành và mọi CSV/mapping. Đã lưu snapshot chỉ đọc kết quả tại
`evidence/holdout_annotation_snapshots/annotatorA_20261209_145426_311581/`.
Không chạy export/ghi đè state qua cửa sổ A đang giữ lock. B vẫn 0/1.342,
0 task, không sao chép nhãn A sang B và chưa tự phê duyệt gold.

Lưu ý để QC độc lập: source_actor/actor_role/deadline_raw/deadline_iso/
deliverable đều trống ở 60 task. Đây chưa được coi là lỗi nhãn; cần B đối
chiếu nguồn để phân biệt không nêu và bỏ sót trường. 24 mục xác nhận rà đủ
trang PDF chưa đánh dấu; không tự xác nhận độ phủ toàn văn/E5 thay người.
Không yêu cầu A nhập lại 1.342 đoạn. Lô máy TRAIN/DEV 162 đề xuất vẫn riêng.

## Đề xuất task TRAIN/DEV tự động ngày 09/12/2026

Người dùng chọn TRAIN/DEV trước, giữ holdout độc lập. Đã tạo lô máy
`data/annotations/task_proposals_train_dev/20261209_140614_732214_7e523a/`
từ 287 TRAIN + 36 DEV (323 unit/67 tài liệu): 272 đề xuất, hàng đợi chính
162 từ 116 unit dương; tái dùng 207 unit âm approved, giữ 110 đề xuất luật
mâu thuẫn ở bảng audit riêng. 20 unit dương không bắt được luật có seed
nguyên unit, vẫn chờ người xác nhận/tách. Trường literal có span kiểm chứng;
scope từng task gợi từ unit là weak, không phải nhãn task gold.

`scripts/propose_train_dev_tasks.py --review-batch <lô> --reviewer-id META01`
mở màn hình đã điền sẵn, chỉ kiểm tra/sửa/xác nhận, không nhập từ form trắng.
Task máy ban đầu reviewer trống, human_reviewed_tasks=0, chưa approved.
Không sửa tasks_gold, bộ 287, gold/split/holdout; 15 file mốc kiểm tra không
đổi hash. 27 test qua và GUI fixture đã kiểm tra. Đây là luật cục bộ + seed
unit gold, chưa là PhoBERT span extraction hoặc metric E3/E4/E5. Xem
`docs/TRAIN_DEV_TASK_PROPOSALS.md`. Cửa sổ holdout người đang làm vẫn riêng.

## Tool QC và gán nhiệm vụ cùng luồng ngày 09/12/2026

Theo yêu cầu giảm thao tác lặp, đã thêm `scripts/holdout_workbench.py` và
`holdout_annotation_core.py`: QC 258 cờ theo 155 nhóm giống chữ, chọn từng
vị trí/duyệt theo lô, preview PDF/ngữ cảnh, tách/gộp unit với mapping giữ
nguồn và guard bảo vệ nhãn. Tab nhiệm vụ mở mặc định, cho gán trường/source
quote ngay; nhãn unit được suy từ task người đã chốt, không bắt làm xong
QC/0-1 trước rồi nhập task lại. F5 xác nhận giữ đoạn/không có nhiệm vụ.

Task có ID riêng, trích dẫn/span kiểm chứng, trường chủ thể/thời hạn/sản phẩm,
tách/gộp/loại và lineage. Giữ nguyên bộ gốc; phiên dẫn xuất ở
`holdout_labels_v1/human_workbench_v1/`. Có role A/B tách nội dung giao diện,
guard mã người gán riêng, một lock ghi, backup/audit và export draft theo
vai trò. Không gọi model/API hoặc tạo prediction holdout. Chưa có nhãn máy
hay tự phê duyệt gold/routing. Xem `docs/HOLDOUT_WORKBENCH.md`.

29 test liên quan đã qua; GUI đã thử trên PDF tổng hợp (chọn nguồn, lưu task,
chốt đoạn, QC batch và export). Đã mở phiên thật role A/META01, ban đầu 0 task,
0/1.342 đoạn hoàn tất, 258 cờ/155 nhóm. 20 file gốc liên quan giữ nguyên hash;
không dùng automation gán nhãn thật. Tiến độ đọc từ workbench, không từ CSV cũ.

## Metadata đã đồng bộ, biểu holdout đã tạo ngày 09/12/2026

Đã áp dụng đúng 24 metadata approved vào `documents_manifest.csv` và biểu
review tổng, có backup trước/sau và receipt. 408 hàng khác của mỗi bảng giữ
nguyên. Bộ `holdout_labels_v1/` trong lô `20261207_074912_493f94d5` gồm 24 văn
bản/19 nhóm, toàn bộ 1.342 unit/1.342 mapping, hai biểu A/B nhãn trống và
context riêng holdout. 258 unit có cờ cần QC phân đoạn; chưa tự gộp/xóa/đổi
ID và chưa đánh dấu checklist trang gốc/độ phủ hoàn tất.

Đã kiểm tra 11 cặp liên quan holdout đều có quyết định người và audit, nhóm
không nối split/pilot/nguồn từng được AI xử lý. Cặp 20 ngoài holdout vẫn chờ
nguồn. Reservation không đổi, vẫn chặn TRAIN/DEV và AI theo ID/hash. Không
chạy model, không tạo gold hoặc số đo holdout. Biểu chỉ có hai nhãn unit
E1/E2; chưa thay thế `tasks_gold`/nhãn routing E3/E4/E5.

Script `scripts/prepare_holdout_labels.py`; receipt/snapshot ở
`evidence/holdout_preparation/20261209_091831_889930_75c246/`.
41 test liên quan qua; biểu A/B thật hợp lệ 0/1.342 và đủ context. Bộ 287
approved, gold/split cũ, nhãn TRAIN và artifact model đã train giữ nguyên.
Manifest corpus có 1 chuyển tiếp metadata đã xác minh, unsafe_source_changes=0;
loader vẫn nạp 287 TRAIN/36 DEV. Xem `docs/TRAIN_HOLDOUT_REFRESH.md`.

## Run TRAIN 287 được xác minh

Run `results/phobert_detection/20261208_150506_approved_train_dev_e16259`
hoàn tất 3 epoch CPU, 287 TRAIN/36 DEV, chọn epoch 3 theo DEV. E1 DEV F1=0,875
(TP7/FP1/FN1/TN27, n=36); E2 oracle F1=0,7692307692 (TP5/FP3/FN0/TN0, n=8).
Checkpoint/đầu ra khớp hash; chưa đánh giá holdout mới hoặc đổi model ứng dụng.
Các ghi chú “chưa train” trong bàn giao 08/12 bên dưới là lịch sử trước run.

## Trainer đã đọc được bộ 287 approved ngày 08/12/2026

`scripts/train_task_phobert.py` hỗ trợ `--approved-train <thư mục approved_train_v1>`
và `--check-data`. Đã kiểm tra dữ liệu thật: 287 TRAIN/36 DEV, không tạo
dataset TEST và không bắt đầu train. Loader kiểm tra snapshot/hash/nguồn,
nhãn approved, giữ nguyên mọi cột của 167 TRAIN cũ, từ chối DEV/TEST/holdout
lọt vào bộ ghép. Không truyền tùy chọn vẫn dùng TRAIN cũ, bảo toàn đối chứng.
Lệnh CPU 2 tầng/3 epoch ở `docs/TRAIN_HOLDOUT_REFRESH.md`; chưa huấn luyện lại
hoặc thay checkpoint ứng dụng. Trainer vẫn dùng unit_text, không dùng context
JSONL làm đặc trưng E2.

13 kiểm thử loader/local AI đã qua; pretrained/config/tokenizer và các gói
torch/transformers/underthesea/psutil có sẵn tại máy. Chưa chạy vòng train mới.

## TRAIN refresh đã approved ngày 08/12/2026

Người dùng xác nhận khóa 120 unit mới thành gold TRAIN và ghép 167 nhãn cũ,
approved toàn bộ phạm vi 287 unit. Đã tạo phiên bản mới `approved_train_v1/`
trong lô `20261207_074912_493f94d5` bằng `scripts/freeze_refresh_train.py`.
120 unit mới và 287 unit ghép đều `label_status=approved`; có mapping, ngữ
cảnh JSONL, danh sách 55 tài liệu TRAIN và `approval_manifest.json` truy vết.
Phân bố bộ ghép: 0/0=179, 1/0=34, 1/1=74. Mọi cột gốc/nhãn/phê duyệt của
167 hàng cũ được giữ nguyên. Gold/split cũ, A/B, draft, quyết định và holdout
reservation không đổi. Không cần hỏi lại phê duyệt lô này.

Snapshot `evidence/batch_freezes/train_refresh_20261207_074912_493f94d5_v1_20261208_145659_898666/`.
`freeze_refresh_train.py --check` đạt: new=120, reused=167, total=287,
current_sources_changed=0. 25 kiểm thử liên quan đều qua. Bộ đã được phép dùng
huấn luyện E1/E2 theo unit; loader hiện tại đã hỗ trợ tùy chọn bộ mới, chưa
chạy train. Không có kết quả E3/E4/E5 mới. Xem `docs/TRAIN_HOLDOUT_REFRESH.md`.

## Đối soát TRAIN đã xong, chờ nghiệm thu ngày 08/12/2026

Đã xác minh 29/29 quyết định của `META01` có nhãn/người duyệt/lý do/thời gian
hợp lệ và khớp audit; hash file hiện hành khớp sự kiện lưu cuối. 44 nguồn
TRAIN khớp hash. Đã xuất `train_refresh_reviewed_candidate.csv` và manifest
trong lô refresh: 120 unit = 91 đồng thuận A/B + 29 quyết định người; phân bố
0/0=76, 1/0=15, 1/1=29. Đây là `reviewed_draft`, `approved=false`,
`training_permitted=false`; chờ người dùng nghiệm thu cuối trước khi khóa
gold mới/ghép 167 TRAIN cũ thành 287 unit. Không gán lại nhãn hoặc train model.
8 test adjudication đã qua. Nguồn A/B, context, snapshot, gold/split và
reservation không đổi. Hướng dẫn/lệnh xuất ở `docs/TRAIN_HOLDOUT_REFRESH.md`.

## QC TRAIN bổ sung ngày 08/12/2026

Lô refresh `20261207_074912_493f94d5`: A (`META01`) và B (`B`) đã đủ 120/120.
Unit/text/mapping A/B/context khớp; tất cả thuộc TRAIN cũ, tách khỏi holdout.
QC trước đối soát: task_present agreement=0,8250, Kappa=0,6285377358;
commune_relevance agreement=0,8416666667, Kappa=0,4818181818 (n=120 mỗi nhãn).
91 unit đồng thuận cả hai nhãn, 29 bất đồng. Đây là QC gán nhãn, không phải
điểm mô hình. Đã tạo QC và hàng đợi draft riêng tại
`train_refresh_annotation_qc.csv`, `train_refresh_adjudication.csv` trong lô;
khi chuẩn bị 0/29 đã đối soát, không tự điền quyết định.

`scripts/adjudicate_batch.py --batch <thư mục lô>` mở đúng TRAIN refresh,
không dùng đầu ra batch 01 cũ. Có ngữ cảnh/toàn văn, bắt buộc người duyệt và
lý do, backup mỗi lần lưu, kiểm tra hash nguồn/hàng đợi và audit không toàn văn.
7 kiểm thử của adjudication đã qua. Giữ nguyên A/B, 167 nhãn TRAIN cũ, gold,
split và model; chưa train lại hoặc tạo gold mới. Xem `docs/TRAIN_HOLDOUT_REFRESH.md`.

## Metadata holdout và tool gần trùng ngày 08/12/2026

Đối chiếu trực tiếp biểu `holdout_metadata_gui_recovered.csv` trong lô refresh
`20261207_074912_493f94d5`: người dùng đã chốt 24/24 metadata, đủ ngày/người
duyệt và trường bắt buộc; 24 nguồn khớp SHA-256. 25 lần lưu có 25 backup và
chuỗi audit khớp. 19 family khớp 19 nhóm dự kiến. Manifest chính chưa được
apply; không yêu cầu người dùng nhập lại metadata.

Đã thêm `scripts/review_near_duplicates.py` để người dùng duyệt hai PDF cạnh
nhau, chốt cùng/khác nhóm với người duyệt, lý do và xác nhận nguồn; có lưu
nháp/tiếp tục, backup/lock/audit, kiểm tra nguồn và mâu thuẫn bắc cầu.
Quyết định lưu riêng tại `near_duplicate_decisions.csv`, không sửa snapshot
20 cặp, metadata đã chốt, gold, split hoặc reservation. 11 cặp liên quan
holdout; cặp số 20 thiếu cả hai file gốc và nằm ngoài holdout. Hai node
exposure tái dùng bản gốc trong manifest qua hash, vẫn giữ identity riêng.
Xem `docs/NEAR_DUPLICATE_REVIEW_TOOL.md`. Chưa chốt cặp thay người dùng và
chưa đóng băng holdout chính thức.

## Tool chốt metadata holdout ngày 07/12/2026

Đã thêm `scripts/review_holdout_metadata.py`, mặc định đúng biểu recovered của
lô 24 văn bản: preview PDF, dùng ngày gợi ý, ngày xác nhận, mã người duyệt một
lần, chốt và tiếp, lưu nháp, tiếp tục hàng chưa chốt. Có kiểm tra ngày lịch,
identity/hash nguồn, lock, ghi atomic, backup mỗi lần lưu và audit không chép
toàn văn. Chỉ ghi biểu recovered; không apply manifest hoặc duyệt gold/nhóm
holdout. Đã quan sát GUI trên lô thật nhưng không chốt thay người dùng; khi bàn
giao vẫn 0/24 approved, có 13 gợi ý. Xem `docs/HOLDOUT_METADATA_TOOL.md`.

## Đối chiếu metadata review ngày 07/12/2026

Đính chính: 353 văn bản còn trống metadata ở manifest chính không có nghĩa chưa
được điền ở biểu review. Review hiện có 371 hàng với family/nguồn/quyền dùng/
access/ẩn danh, 80 hàng có ngày và approved; manifest chính mới có 79 bộ đầy đủ.
Có 1 hàng approved chưa apply. 292 văn bản bổ sung đã được điền các trường dùng
chung theo chính sách người dùng xác nhận trước; 352/353 vẫn chưa có doc_date
được chốt, 135 có date_suggestion. 61 văn bản thiếu nguồn được giữ nguyên.

24 ứng viên holdout đều đã có 5 trường dùng chung trong review, 13 có gợi ý
ngày, chưa có doc_date. Đã tạo `holdout_metadata_gui_recovered.csv` trong lô
refresh bằng cách bổ sung từ review, không đổi file gốc/manifest hoặc duyệt
thay người dùng. Tiếp tục dùng bản recovered; không yêu cầu lại nguồn/quyền dùng
đã cung cấp. Ngày, family/group và trạng thái phê duyệt vẫn cần xác nhận.

## Chuẩn bị TRAIN/holdout mới ngày 07/12/2026

Đã tạo lô `data/annotations/research_refresh/20261207_074912_493f94d5/`:
167 unit TRAIN cũ thêm ngữ cảnh, 120 unit mới từ 44 văn bản TRAIN với biểu A/B
nhãn trống; dự kiến giữ riêng 24 văn bản/19 nhóm cho holdout mới. Kiểm tra trực
tiếp 432 nguồn: 371 ok, 61 thiếu. 353 văn bản ngoài split cũ đều thiếu metadata
bắt buộc; 0 văn bản mới metadata-ready. Vì vậy holdout chỉ là ứng viên chờ
nguồn/quyền dùng/ngày/family/access/ẩn danh và nhóm gần trùng được xác nhận.

Đã rà 20 cặp gần trùng mới, không phát hiện nhóm ứng viên nối chéo split cũ.
Reservation tại `data/splits/research_refresh_holdout_reservation.json`;
chặn TRAIN/DEV và phân tích AI theo identity/hash của tài liệu được giữ riêng.
Không sửa gold/split cũ, không huấn luyện, không tự duyệt nhãn/metadata và chưa
có holdout gold mới. Xem `docs/TRAIN_HOLDOUT_REFRESH.md` để mở biểu review.

## TEST đã được đánh giá ngày 07/12/2026

Người dùng đồng ý chốt bản PhoBERT 2 tầng epoch 2 theo tiêu chí DEV trước đó
và đánh giá TEST. Đã khóa model/preprocessing/ngưỡng/source hash trước khi mở
TEST, không thử model khác trên TEST. 37 unit/12 văn bản: E1 P/R/F1=
0,6000/0,4615/0,5217 (TP6,FP4,FN7,TN20). E2 oracle n=13: P/R/F1=
0,7500/0,9000/0,8182 (TP9,FP3,FN1,TN0), vẫn nhận nhầm cả 3 mẫu ngoài phạm vi.
Phát hiện unit nhiệm vụ cấp xã sau E1+E2: P/R/F1=0,6000/0,6000/0,6000;
không phải E5. Chưa đủ căn cứ nói chất lượng nghiệp vụ tốt.

Run `results/heldout_test/20261207_073422_237666a0/`, khóa tại
`evidence/heldout_test/selection_lock.json`. Chi tiết tại
`docs/PHOBERT_HELDOUT_TEST.md`. TEST từ nay đã được sử dụng; không tối ưu theo
lỗi TEST rồi gọi lần đo sau là đánh giá độc lập. Manifest cũ được giữ nguyên;
ghi chú `chưa chạy TEST` bên dưới chỉ còn là lịch sử. Gold/split/model/app
giữ nguyên, chưa có kết quả E3/E4/E5.

## E2 riêng có ngữ cảnh ngày 07/12/2026

Đã thực hiện một cấu hình E2 riêng: PhoBERT full checkpoint epoch 3 đóng băng,
feature unit + ngữ cảnh trước + cờ chủ thể; MLP binary trên 64 nhiệm vụ TRAIN
(45 cấp xã/19 ngoài phạm vi), chọn checkpoint epoch 4 trong 20 epoch head theo
balanced accuracy DEV, ngưỡng cố định 0,5. E2 oracle n=8: TP=3,FP=1,FN=2,TN=2,
P/R/F1=0,7500/0,6000/0,6667; balanced accuracy=0,6333. FP giảm từ 3 xuống 1 so
với joint full, nhưng Recall giảm nên chưa thay model ứng dụng. E1 và gold/split
giữ nguyên; không mở TEST. Run `results/e2_context/20261207_071552_dev_399bbb/`;
chi tiết và giới hạn tại `docs/E2_CONTEXT_DEV.md`. Có script suy luận kiểm tra
checkpoint riêng, chưa tích hợp E2 mới vào app.

## Fine-tune toàn bộ PhoBERT ngày 07/12/2026

Đã chạy `train_task_phobert.py --train-layers 12`: cập nhật toàn bộ 135.000.579
tham số, gồm embedding, 12 encoder và classifier, 3 epoch CPU trên cùng
167 TRAIN/36 DEV. Checkpoint epoch 3: E1 P/R/F1=0,8889/1,0000/0,9412 (n=36);
E2 oracle=0,5714/0,8000/0,6667 (n=8). Trung bình F1=0,8039 thấp hơn bản 2 tầng
0,8132, nên giữ nguyên model ứng dụng hiện tại. Không mở TEST hoặc sửa gold/split.
Run `results/phobert_detection/20261207_013735_target_dev_8e58f6/`; xem
`docs/PHOBERT_FULL_DEV.md` cho cấu hình, artifact và giới hạn.

## PhoBERT và embedding cục bộ ngày 07/12/2026

Theo yêu cầu triển khai pipeline tối giản, đã fine-tune 2 tầng encoder cuối và
classifier PhoBERT-base trên 167 unit TRAIN, đánh giá 36 DEV, 3 epoch CPU. Chọn
epoch 2 theo DEV: E1 P/R/F1=1,0000/0,7500/0,8571 (n=36); E2 oracle
0,6250/1,0000/0,7692 (n=8, cả 8 đều dự đoán cấp xã). Không chạy TEST hoặc E3–E5.
Thời gian vòng train/dev khoảng 85,6 giây, RSS khoảng 1,3 GiB. Run và giới hạn
tại `docs/PHOBERT_UNIT_DEV.md`. Không sửa gold/split/ID/baseline đã khóa.

Đã nối model vào ứng dụng nghiệp vụ qua `ai_runtime.py`, bật bằng
`config/ai_runtime.json`; embedding MiniLM gợi ý phòng theo từng nhiệm vụ với
căn cứ/hiệu lực và abstention. Ngưỡng cosine vận hành chưa được đo E4.
Trích trường vẫn dùng luật có nguồn, chưa có checkpoint trích xuất quan hệ.
Model thật đã qua HTTP smoke với DB/tài liệu/đơn vị tổng hợp; không gửi dữ liệu
ra ngoài hoặc tự nhập dữ liệu nghiên cứu vào ứng dụng. Xem `docs/AI_PIPELINE.md`.

## Ứng dụng nghiệp vụ theo xác nhận người dùng ngày 04/12/2026

Người dùng làm rõ: cần hệ thống frontend/backend cho cán bộ thao tác nghiệp vụ,
không phải công cụ gán nhãn. Đã tách ứng dụng ở `apps/govdoc/`: React/Vite,
FastAPI/SQLite, DB riêng tại `data/operational/`. Không đọc corpus, gold hoặc
split. Các luồng đã có: tiếp nhận văn bản, lập công việc, chuyển phòng, giao
chuyên viên, xử lý, báo cáo hoàn thành, nghiệm thu, thu hồi/hủy và lịch sử.
Quản trị khai báo cơ cấu/nhân sự trong ứng dụng; không tự nạp cấu hình dự thảo.
Giao việc thủ công không phụ thuộc tiến độ nghiên cứu/huấn luyện. Máy chỉ hỗ trợ
đề xuất bằng luật cục bộ, chưa PhoBERT. Chạy localhost bằng
`scripts/govdoc_web.py`. Bản web review cũ được giữ ở `task_review_web.py`/`web/`,
không còn là entrypoint nghiệp vụ. 104 unittest đạt, frontend build đạt; chưa
visual QA bằng ảnh. Xem `docs/DOCUMENT_OPERATIONS.md`.

## Workbench nhiệm vụ local ngày 02/12/2026

Đã thêm `task_workbench.py` và lõi `task_workbench_core.py`: đề xuất nhiệm vụ từ
segment có nguồn/khoảng ký tự, review trường, thêm/tách/gộp/loại giữ lineage,
routing theo task, lựa chọn người duyệt và audit/backup/lock. Chỉ chọn tài liệu
train/dev; không thay gold E1/E2 hoặc chạy TEST. Extractor hiện dùng luật cục bộ,
chưa phải PhoBERT. Chưa có kết quả đánh giá E3–E5.

`config/units_DRAFT_REVIEW.json` mới có 4 phòng theo tài liệu đã cung cấp, chưa
đủ danh mục/hiệu lực; gợi ý ở chế độ preview và quyết định chỉ provisional,
không ghi final_unit. `config/units.json` giữ nguyên chưa xác nhận.
Phiên mẫu cuối ở `data/annotations/task_workbench/20261202_103319_d07becc6/`:
19 segment DEV, 5 đề xuất chưa duyệt. Xem `docs/TASK_WORKBENCH.md`.

## Gold v2 và đo lại DEV ngày 02/12/2026

Người dùng hoàn thành và xác nhận 8 review DEV: 5 keep, 3 change. Gold v2 có
240 unit, phân bố 155 `0/0`, 25 `1/0`, 60 `1/1`; giữ nguyên ID/text/mapping/split.
File: `data/annotations/gold_batch_01_units_approved_v2.csv`, manifest/snapshot
v2 riêng, không sửa v1. Dự đoán luật DEV đã đối chiếu bất biến với run v1.
Metric trên v2: E1 P/R/F1=0,3846/0,6250/0,4762 (n=36); E2 oracle
1,0000/0,6000/0,7500 (n=8). Chênh lệch do thay gold, không phải cải tiến mô hình.
82 unittest đạt. Xem `docs/BASELINE_UNIT_E1_E2_DEV_V2.md`. Chưa chạy TEST/PhoBERT.

## Baseline E1/E2 DEV ngày 02/12/2026

Đã nối gold annotation-unit với baseline luật qua `scripts/unit_detection.py`.
Split batch 01 khóa theo tài liệu/nhóm: train 167 unit/55 văn bản, dev 36/12,
test 37/12; 17 tài liệu pilot và nhóm liên quan chỉ thuộc train.
Đã chạy DEV: E1 P/R/F1 = 0,3846/0,5000/0,4348 (n=36); E2 oracle =
1,0000/0,3750/0,5455 (n=10). Chưa chạy TEST hoặc huấn luyện PhoBERT.
Xem `docs/BASELINE_UNIT_E1_E2_DEV.md` cho phạm vi, hạn chế và đường dẫn bằng chứng.
Phần này mới hơn các ghi chú trạng thái bên dưới.

Đã phân tích 15 unit lỗi dev, tương ứng 13 lỗi E1 và 5 lỗi E2 (3 unit giao nhau).
Tám unit được đánh dấu cần rà tiêu chí/gold, bao gồm khối nơi nhận/chữ ký,
tiêu đề chủ thể, câu kết, kiến nghị và trường hợp chủ thể chuyển sang mục khác.
Xem `docs/DEV_ERROR_ANALYSIS_BATCH01.md`. Chưa sửa gold/luật và chưa chạy TEST.

Đã chuẩn bị hàng đợi riêng 8 unit tại `data/annotations/batch01_dev_label_review.csv`;
mở `scripts/review_dev_units.py --reviewer-id ADJ02` qua Python `.venv` để rà.
Tool giữ quyết định và lý do riêng với manifest hash, backup, lock và audit;
không tự áp dụng vào gold hoặc tính lại metric. Ban đầu 8/8 hàng ở trạng thái pending.

## Batch 01 approved ngày 02/12/2026

Người dùng đã xác nhận dùng các quyết định đối soát làm nhãn cuối. Đã tạo
`data/annotations/gold_batch_01_units_approved.csv`: 240 unit từ 79 văn bản,
186 unit thống nhất A/B và 54 unit được đối soát. Phân bố nhãn: 153 `0/0`,
24 `1/0`, 63 `1/1`. A/B và file đối soát draft vẫn được giữ nguyên.

Snapshot nguồn, mapping, QC và hash approved tại
`evidence/batch_freezes/gold_batch_01_20261202_014626_422048/`.
Đây là gold cấp annotation unit cho E1/E2; chưa có split hay kết quả mô hình.
Cần rà family và tài liệu đã dùng trong pilot/phát triển trước khi khóa test.


## Cập nhật đối chiếu trực tiếp ngày 25/11/2026

- `documents_manifest.csv`: 432 văn bản với 432 `document_id` duy nhất.
- `candidate_segments.csv`: 55.586 segment với 55.586 `segment_id` duy nhất.
- Biểu review metadata đã sync đủ 432 hàng: giữ nguyên 79 hàng `approved`, thêm 353 hàng `needs_review`; backup và audit đã được tạo.
- 353 văn bản vẫn thiếu các trường metadata bắt buộc; chưa được coi là metadata-ready.
- Đối chiếu file nguồn theo đường dẫn và SHA-256: 371 tài liệu `ok`, 61 tài liệu thiếu file tại đường dẫn manifest; không có trường hợp file đúng đường dẫn nhưng sai hash.
- Danh sách khôi phục nguồn được xuất tại `results/quality/raw_source_status.csv`; không chứa nội dung văn bản.
- 26 file trong `data/raw/` là đường dẫn/bản tên khác có hash đã xuất hiện trong manifest; chúng không khôi phục được 61 nguồn đang thiếu.
- G0 đã refresh có backup: 55.583 unit proposals và mapping 55.586 hàng, phủ mỗi segment đúng một lần.
- Trạng thái G0: 80 `pilot_approved`, 38.191 `identity_proposed`, 17.312 `needs_segmentation_review`; 20.215 unit mới đủ điều kiện theo các gate hiện tại.
- Có 34 cặp family heuristic; 41 hàng metadata review đã được cập nhật cột gợi ý dẫn xuất, không đổi metadata/trạng thái do người duyệt nhập.
- Batch 01 vẫn có 240 unit từ khung 79 văn bản cũ; A/B chưa gán nhãn. `tasks_gold.csv` vẫn rỗng, chưa có split và `config/units.json` chưa được xác nhận.
- Chưa chạy huấn luyện, chưa có checkpoint/metric PhoBERT và chưa có kết quả E1–E5.
- Kiến trúc kế thừa GovDoc ở mức pattern/task-level được chốt tại `docs/ADR_GOVDOC_TASK_LEVEL.md`; không sao chép mã GovDoc và không dùng Qwen cho extraction/routing.

**Bước tiếp theo:** khôi phục/xác minh 61 file nguồn, review metadata 353 văn bản, xử lý family và các quality gate G0 trước khi lấy batch mới. Không dùng routing review khi chưa có `tasks_gold`, split và cấu hình đơn vị thật.

Trong khi chờ khôi phục 61 nguồn, có thể review 292 văn bản mới có nguồn `ok` bằng
`scripts/review_manifest_metadata.py gui --only-source-ready`; 61 hàng `missing`
vẫn được giữ nguyên và tự động bỏ qua trong chế độ này.

Người dùng đã xác nhận 292 PDF mới có cùng nguồn/chính sách sử dụng với 79 văn bản
đã duyệt. Có thể prefill nguồn lưu trữ, `family_id` tạm, quyền sử dụng, mức truy cập
và ẩn danh bằng `autofill --only-source-ready`; kết quả vẫn là `needs_review`, không
tự điền người duyệt và không tự approve.

Prefill đã chạy có backup: 292/292 hàng nguồn hợp lệ chưa duyệt đã có nguồn lưu
trữ, `family_id` tạm, quyền sử dụng, mức truy cập và ẩn danh; 61 hàng thiếu nguồn
và 79 hàng approved không thay đổi. `reviewer_id` chưa được tự điền.

OCR/text cục bộ đã tạo gợi ý ngày cho 292 PDF tại
`results/quality/source_ready_date_ocr.csv`: 125 `high`, 6 `medium`, 4
`filename_only`, 123 `ambiguous`, 34 `none`, không có lỗi xử lý. 135 ngày ứng viên
đã được nhập vào cột `date_suggestion` của biểu metadata; `doc_date` và
`review_status` không bị tự động thay đổi.

## Cập nhật đối chiếu trực tiếp ngày 19/11/2026

Phần cập nhật này mới hơn các con số bàn giao 17 văn bản/1.315 đoạn ở bên dưới:

- `documents_manifest.csv`: 79 văn bản.
- `candidate_segments.csv`: 27.973 block, 27.973 `segment_id` duy nhất, không có text trống.
- Manifest còn thiếu 62 `family_id`, 21 `doc_date`, 79 `source_url_or_archive` và 62 hàng ở các trường quyền truy cập/ẩn danh.
- Pilot v1: A/B hoàn thành 80/80; raw agreement 0,8875 và Kappa 0,6842 cho `task_present`; raw agreement 0,8750 và Kappa 0,6429 cho `commune_relevance`.
- Adjudication đã xử lý 16 trường hợp bắt buộc; một đơn vị được ghép từ bốn block có mapping.
- Pilot approved có 80 annotation units: `0/0` = 55, `1/0` = 1, `1/1` = 24.
- Bản khóa: `data/annotations/pilot_units_approved.csv` và `evidence/pilot_freezes/pilot_v1_20261119_074050_542202/`.
- Đây là pilot approved, chưa phải gold toàn corpus và chưa phải kết quả E1–E5.
- Hai bộ dữ liệu ngoài PAP_NER và OTA đã được pin/chuẩn hóa; PhoBERT PAP_NER có script huấn luyện nhưng chưa có full GPU run được xác nhận.
- Bước tiếp theo: hoàn thiện metadata/family, tạo annotation units ổn định toàn corpus rồi mới chọn lô mở rộng; xem `docs/GOLD_EXPANSION_PLAN.md`.
- G0 đã tạo 27.970 unit proposals và mapping phủ đủ 27.973 segment; 7.675 unit cần review phân đoạn, 20.215 identity proposal, 80 pilot approved.
- Có 3 cặp family gợi ý; chưa tự cập nhật `family_id`.
- `manifest_metadata_review.csv` đã hoàn tất 79/79 và áp dụng có backup; manifest không còn ô metadata bắt buộc trống, ID/filename/SHA-256 không đổi.
- G0 đã refresh: 79/79 tài liệu metadata-ready và 20.215 unit identity mới đủ điều kiện lấy mẫu; 7.675 unit vẫn cần review phân đoạn.
- Batch 01 đã tạo 240 unit từ đủ 79 tài liệu, không trùng pilot; A/B đang 0/240 và chưa có nhãn.
- `annotate_units.py` hỗ trợ ngữ cảnh ±3/toàn văn, F5/F6/F7, backup/lock/audit và không hiển thị heuristic.

## 1. Môi trường đã xác nhận

- Windows 11 + VS Code; người dùng làm việc tại `D:\2025\src\SF2026_Research_Kit`.
- Python 3.11 đã dùng để tạo `.venv`; lệnh `python scripts/workflow.py init` đã chạy thành công.
- Tesseract OCR đã được Windows nhận diện qua PATH; `tesseract --list-langs` trả về `eng`, `osd`, `vie`. Không cần Ubuntu/WSL/Docker.

## 2. Ingest đã chạy

Lệnh:

```powershell
.\.venv\Scripts\python.exe scripts\workflow.py ingest
```

Đầu ra người dùng đã báo:
- **17 file PDF**, **1.315 đoạn** được đọc.
- Một cảnh báo: file `5. Nhân lực phụ trách CNTTCĐS.pdf`, **trang 3** cần OCR/kiểm tra.
- Khi chạy `ingest` đầu tiên, terminal có cảnh báo `fitz API is deprecated`; không làm dừng xử lý.

Đối chiếu trên **bản `candidate_segments.csv` đã gửi trong cuộc trò chuyện**:
- 1.315 dòng; 17 `document_id`; 1.315 `segment_id` duy nhất.
- Trường hiện có: `document_id`, `segment_id`, `source_location`, `segment_text`.
- 365 đoạn có dưới 20 ký tự.
- 393 dòng thuộc nhóm `segment_text` lặp ít nhất một lần (nhiều thể thức/tiêu ngữ/số trang); không đồng nghĩa 393 lỗi hoặc văn bản trùng.
- Không có dòng nguồn `page:3` đối với `document_id` bắt đầu bằng `5_` trong **bản CSV đã cung cấp**. Chưa xác nhận trang đó trắng hay đã OCR lại; không kết luận rằng OCR thất bại nếu chưa mở PDF gốc.
- Một số bảng bị phân mảnh thành nhiều đoạn; đoạn ngắn không được xóa hàng loạt vì có thể chứa thời hạn/chủ thể.
- Dataset hiện tập trung chủ yếu vào văn bản của một phường, cần thận trọng khi khái quát hóa.

**Chưa có xác nhận người dùng đã chạy lại `ingest --ocr --force`**, chưa có bản CSV mới sau OCR. Không được chạy ghi đè tự động.

## 3. Mã nguồn hiện tại

- `scripts/workflow.py` có các lệnh: `init`, `ingest`, `prepare-annotations`, `validate`, `qc-labels`, `split`, `predict-detection`, `evaluate-detection`, `predict-routing`, `evaluate-routing`, `evaluate-extraction`, `evaluate-e5`, `audit`.
- Đã có baseline sơ bộ rule/embedding/hybrid; **không có** script huấn luyện PhoBERT/LLM.
- E3 hiện đánh giá Exact Match ở điều kiện `task_id` gold (oracle); **không** phải đo E5.
- E5 hiện là chỉ số theo mẫu số gold, **chưa tính FP dự đoán thừa** để công bố Precision/F1 cuối chuỗi.
- `config/units.json` cần bổ sung chức năng và căn cứ đúng của các phòng; ví dụ giả không dùng cho nghiên cứu.
- Các lệnh `ingest`, `prepare-annotations`, `split` có cơ chế hạn chế ghi đè; `--force` vẫn có nguy cơ mất dữ liệu hoặc đổi ID.

## 4. Chưa thực hiện/chưa có bằng chứng

- Chưa hoàn tất metadata của 17 văn bản trong `documents_manifest.csv` (cần kiểm tra file thật).
- Chưa có bộ nhãn `segments_gold`/`tasks_gold` được con người duyệt và xác nhận (theo thông tin cuộc trò chuyện).
- Chưa thực hiện kiểm tra thống nhất giữa hai người gán nhãn.
- Chưa có tập train/dev/test chính thức và chưa chốt phiên bản danh mục phòng, nhãn.
- Chưa có thí nghiệm E1–E5 dùng nhãn/dữ liệu thật được đánh giá đầy đủ.
- Chưa có kết quả khoa học để điền lại Bảng 3/Hình 3.
- Chưa hoàn tất ví dụ truy vết, hình vector, template hội thảo, literature matrix.

## 5. Công việc gần nhất

1. Audit workspace **chỉ đọc**: kiểm tra CSV, mã, `git status` (nếu có repo), tập file, hàng trống/trùng, trang OCR và tên cột.
2. Xác nhận trạng thái trang 3 của PDF số 5 từ file gốc; nếu là ảnh có nội dung, hướng dẫn OCR an toàn có bản sao lưu trước; KHÔNG tự chạy `--force`.
3. Hỗ trợ chỉnh/sinh **báo cáo chất lượng dataset ở chế độ không phá hủy**; chuẩn bị tập pilot 50–100 đoạn đa dạng có mẫu âm tính, vẫn giữ `segment_id` gốc.
4. Xây dựng/đối chiếu quy tắc gán nhãn với `docs/ANNOTATION_GUIDE.md`; quyết định khi nào đoạn được tách thành nhiều `task_id`.
5. Sau khi người dùng đồng ý: tạo biểu pilot, làm QC, rồi mở rộng gold. Chỉ khi gold đủ tốt mới triển khai mô hình/metric.
