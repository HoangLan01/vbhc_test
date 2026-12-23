# Hành động Codex nên thực hiện khi nhận bàn giao

## Sau yêu cầu commit/push và nối thử app ngày 17/12/2026

Bản nghiên cứu đã push `e018559` lên origin/main; nhánh hiện hành
`feat/research-pipeline-app` có adapter/app/test/hướng dẫn chưa commit.
Không commit tiếp khi người dùng chưa yêu cầu. Mở `Mo_App_Pipeline_Moi.cmd`
để dùng DB thử riêng, cổng8766. Đọc `docs/RESEARCH_PIPELINE_APP.md`.
Không đổi model/ngưỡng, không train, không sửa gold hoặc bỏ guard holdout.
Giữ code E5 cũ vì 94 hash source hiện vẫn khớp. Đã smoke model thật trên
nguồn tổng hợp đến nghiệm thu; visual QA còn thiếu do browser host unavailable.
Tiếp tục từ adapter, không xây lại app hoặc gọi trial đã nghiệm thu công vụ.

## Sau yêu cầu bỏ339 review thủ công, vẫn giữ E5 ngày17/12/2026

Người dùng đã yêu cầu dùng bộ chấm tự động, không rà339 hàng. Đã làm và
chạy `evaluate_e5_automatic.py`, protocol `e5_auto_evaluation_v1.json`.
Đọc `docs/E5_AUTOMATIC_RESULTS.md`. Kết quả85 gold/330 prediction:41 TP,
289 FP,44 FN; P12,42/R48,24/F1 19,76%. Bản ghi nghiêm ngặt8 fields gồm
phòng:5 TP, F1 2,41%. Không sửa số, tune lại ngưỡng hay train tiếp.

Output `results/e5_pipeline/20261217_frozen_v1/automatic_evaluation_v1`.
30 test E5 qua, kiểm hash/inventory/29 file gốc không đổi. Không tạo reviewer
hoặc xác nhận coverage giả; không bắt người dùng quay lại tool matching339.
Matching tự động dùng IoU nguồn≥0,5 +token F1≥0,5, một-một; fields NFC/space.
Đây là E5 thăm dò/conditional trên reference hiện có, semantic coverage
chưa chứng nhận đầy đủ và protocol được lập sau prediction, không test mới.
Ưu tiên tổng hợp/viết bài từ bằng chứng đã có; chỉ làm tiếp khi người dùng yêu cầu.

## Sau chốt23 phòng và chạy E5 ngày17/12/2026

Người dùng đã xem/chấp nhận cụ thể23 phương án, đã ghi receipt theo lô
`e5_routing_packets/20261217_pending23/acceptances/20261217_023847_361441`.
Reference hiện hành `e5_references/20261217_routes_confirmed_v1`:116 task,
85 cấp xã có phòng,31 ngoài; không hỏi lại23 hoặc27 quyết định cũ. State
GUI79 giữ nguyên, counter23 pending ở đó không phản ánh receipt riêng mới.

Pipeline raw thật đã complete `results/e5_pipeline/20261217_frozen_v1`:
24 PDF/110 trang/1.342 segment/2.088 detector pieces/330 prediction.94 hash
source và6 artifact hợp lệ; rawtext khớp snapshot1.342/1.342 ở hậu kiểm.
Không quote gold làm predictor input; không TRAIN/không đổi model nghiệp vụ.

Matching hiện hành `matching_final_reference` trong run:76 cặp đề xuất,
9 gold chưa ghép/254 output chưa ghép; chưa là metric. Tool
`review_e5_matching.py`, launcher `Mo_Tool_Matching_E5.cmd` đã mở thật.
23 test E5 và27 hồi quy gold qua. Tool giữ đủ inventory, sửa/tách cặp,
review unmatched theo lô và xác nhận coverage theo lô; không tự bấm thay
người. Chấm khi đã đủ matching/phòng/coverage24 docs, không tạo điểm trước.
Đọc `docs/E5_PIPELINE_MATCHING.md`. Ưu tiên khép đánh giá/viết bài, không
tune tiếp theo run đã xem. Chưa công bố E5 P/R/F1 hoặc gọi test độc lập mới.

## Sau người dùng rà xong79 ngoại lệ E5 ngày17/12/2026

Đã kiểm thật79/79, giữ55/loại24, reviewerMETA01, revision80.55 giữ gồm50
cấp xã/5 ngoài;27 đã chốt phòng,23 pending. Không yêu cầu rà/nhập lại79
hoặc suy pending từ proposals_PENDING bất biến.80 audit/backup hợp lệ,
29 file gốc không đổi, không task text trùng/quote chồng trong61+55.
Snapshot/report ở `evidence/e5_coverage_review_checks/20261217_reviewed/`;
đọc `docs/E5_COVERAGE_REVIEW_RESULTS.md`.

Đã chuẩn bị preview luật cho đúng23 phòng còn thiếu (chưa gold;13 có chọn,
10 abstain). Không tự áp phòng hoặc coi review79 là đủ semantic110 trang.
Giữ quyết định trường đã lưu, không train thêm. Sau chốt phòng/độ phủ và
pipeline/matching mới chấm E5 đủ bản ghi; tạo goldversion mới, không đè61 cũ.

## Tool desktop E5 thay HTML ngày16/12/2026

Người dùng phản hồi HTML chỉ xem không thao tác được. Đã có
`review_e5_coverage.py`/`e5_coverage_review_core.py`; launcher
`Mo_Goi_Ra_DoPhu_E5.cmd` hiện mở desktop, đã mở cửa sổ thật. Không quay lại
yêu cầu sửa HTML/JSON. Tiến độ thật lấy `--check` hoặc `desktop_review/state.json`
của gói79; không suy chưa làm vì proposals_PENDING vẫn bất biến.
9 test packet/review qua, ảnh GUI fixture đã kiểm; nguồn/gold cũ không đổi.
Save/F5/F8 là thao tác người, không gọi trên dữ liệu thật để giả xác nhận.
Export chỉ xuất review, chưa ghép gold hoặc xác nhận coverage110 trang.

## Sau tạo gói79 ngoại lệ E5 ngày16/12/2026

Đọc `docs/E5_COVERAGE_PACKET.md`, đúng gói
`data/annotations/e5_coverage_packets/20261216_source_review_v1/`.
Có40 đề xuất cấp xã,14 chốt phạm vi,19 ngoài cấp xã,6 ủy quyền/giấy mời;
16 trường hợp chưa gợi ý0/1. Chưa human confirmed, chưa có acceptance
script; không diễn giải “khẩn trương làm đi” là phê duyệt nhãn cụ thể.
Người dùng chỉ chạy TRAIN, Codex lo máy/inference khác. Giữ61 task cũ.
Gói chưa khẳng định đủ semantic coverage110 trang, không chấm E5 sớm.
Sau quyết định nhãn rõ, tạo approved version riêng/mapping/audit, không
ghi đè gold/state hoặc đổi unit labels để chạy cho qua.

UI phân luồng đã có nền React/API; kiểm luồng và adapter sau, không xây lại
hoặc nói structured checkpoint đã vào nghiệp vụ. Ưu tiên khép bằng chứng bài.

## Ưu tiên E5 sau rà trang ngày16/12/2026

Người dùng chỉ chạy lúc TRAIN; Codex lo máy/inference/thực nghiệm và audit
độ phủ. Đọc `docs/E5_COVERAGE_AUDIT.md`.24 PDF/110 trang đủ file/hash;
7 trang không segment đã xem ảnh, là trắng/số trang.8 trang scan đã xem.
Nhưng kế hoạch399 có giao việc trang4–5 mà gold61 task không có task nào:
không được coi24 docs đã đủ gold hoặc chấm prediction đúng thành FP.

Đã lưu2 ví dụ machine-proposed có offset ở evidence visual_findings,
chưa là danh sách đầy đủ/chưa human confirmed. Tiếp tục rà nguồn, gom gói
ngoại lệ điền sẵn; giữ61 task/ID/split/unit gold và mọi review cũ. Chỉ xin
chốt các nhãn thật sự cần thêm/sửa sau khi gói cụ thể đã hoàn thiện.
Không tự xác nhận gold/đủ24 docs, không train thêm hoặc bỏ văn bản khó.

## Sau kiểm chứng structured run e47578 ngày16/12/2026

Người dùng đã train xong; đã tái suy luận và kiểm chứng cùng29 DEV/252 TRAIN.
Đọc `docs/TARGET_FIELD_STRUCTURED_RESULTS.md`. V2 giảm FP và tăng record
5/29→9/29, nhưng mất recall/span actor/hạn và TRAIN nonempty EM giảm;
chưa đạt lấy đủ cụm toàn diện. Role TRAIN0/26 cũng cần chú ý.
Không đưa lệnh train lại chỉ để kiểm tra, không tự tăng epoch/đổi ngưỡng
sau kiểm chứng hoặc sửa nhãn. Giữ checkpoint epoch3/model nghiệp vụ/holdout.
Nếu user yêu cầu sửa tiếp, cần cân bằng null với recall và kiểm role,
không chỉ tăng độ đúng ô trống; thí nghiệm phải tiếp tục công khai DEV bias.

## Sau yêu cầu sửa full-span/false positive ngày16/12/2026

Đã có `structured_span_v2`, chưa train thật; người dùng yêu cầu Codex sửa
và chỉ đưa lệnh khi cần train. Đọc `docs/TARGET_FIELD_STRUCTURED.md` và đưa
đúng lệnh `--architecture structured_span_v2` trên bộ approved252 TRAIN/29 DEV.
Không đưa lại lệnh boundary v1 hoặc yêu cầu gán nhãn lại. Không tự train.

Thay loss/decoder full-span-vs-null, bỏ positive replacement sampling;
mask structured khi gold bị cắt cửa sổ. Giữ BIO/nhãn cũ/holdout và tiêu chí
field score. Chưa có bằng chứng tốt hơn. Khi user train xong, kiểm run mới
trong `results/target_field_structured_v2/`, cùng29 DEV và TRAIN fit, cả FP/
nonempty EM/record; không chỉ tuyên bố từ F1 span. Model nghiệp vụ giữ nguyên.

## Sau kiểm chứng boundary run 511213 ngày 16/12/2026

Người dùng đã train xong; không đưa lại lệnh/yêu cầu chạy lại. Đọc
`docs/TARGET_FIELD_BOUNDARY_RESULTS.md`: epoch3, field score DEV tăng
0,4393→0,5114 nhưng record đúng giảm7/29→5/29; sản phẩm vẫn0/11 EM.
Tái suy luận checkpoint khớp. Chưa đủ cơ sở thay model nghiệp vụ hoặc
tuyên bố tốt hơn toàn diện; không tự train thêm/tune holdout/sửa nhãn.
Nếu tiếp tục cải thiện, ưu tiên full-span và false positive của chủ thể/
sản phẩm; giữ tiêu chí đánh giá đồng thời span/nonempty/record.

## Sau triển khai head/presence/decoder ngày 16/12/2026

Đã có kiến trúc tùy chọn `boundary_joint_v1`: residual BIO, head biên,
presence pool token và decoder một span so với null. Đọc
`docs/TARGET_FIELD_BOUNDARY.md`. Tái dùng bộ approved 252 TRAIN/29 DEV;
không yêu cầu người dùng gán lại hoặc xác nhận lại. Chưa train bản mới,
không tuyên bố tốt hơn. Người dùng đã chọn tự train; đưa lệnh trong tài liệu,
không tự khởi động lượt train thật. Run mới ở `results/target_field_boundary_v1`.

Khi người dùng train xong: kiểm completion/hash, tái suy luận DEV bằng tool
comparison đã hỗ trợ architecture; đối chiếu cùng29 DEV và kiểm TRAIN fit.
Giữ tiêu chí field score, nhãn/split/holdout/run cũ và model nghiệp vụ.
Không sửa source hashes của run lịch sử cho khớp mã đã phát triển tiếp.

## Sau kiểm chứng run TRAIN bổ sung 3f2ca4 ngày 16/12/2026

Người dùng đã train xong `20261216_023257_3f2ca4`; đã tái suy luận/chấm DEV và
so run trước trên cùng29 record. Đọc `docs/TARGET_FIELD_SUPPLEMENT_RESULTS.md`.
Không yêu cầu chạy lại để kiểm đơn thuần: checkpoint epoch3 hợp lệ, 7/29 record
đúng nhưng field score tổng giảm. Chưa có bằng chứng model mới tốt hơn toàn diện.

Nếu user yêu cầu cải thiện: ưu tiên head/presence/span decoder vì TRAIN fit
cũng thấp (actor8/83, sản phẩm19/48). Không mặc định chỉ cần thêm dữ liệu hoặc
tăng epoch. Bỏ presence gate riêng lẻ đã thử trên cache làm record giảm2/29,
không áp thẳng. Giữ nhãn đã chốt và DEV; không sửa nhãn/tune bằng holdout.
Các hướng dẫn người dùng chưa train ở dưới là lịch sử trước run hoàn tất.

## Sau chấp nhận lô TRAIN bổ sung ngày 16/12/2026

Đã được yêu cầu xác nhận luôn 100 mẫu và trả lệnh để người dùng tự train.
Dataset mới đã approved tại
`data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1/`:
252 TRAIN/29 DEV, check-data thành công. Không hỏi lại hoặc bắt rà 99 mẫu GUI
còn pending: state GUI được giữ nguyên, approval theo lô có receipt riêng.
Giữ 1 review GUI thật; phần còn lại không được giả thành các thao tác người.

Đưa lệnh trong `approved_fields_v1/train_command.txt` cho đúng bộ bổ sung,
không trỏ bộ cũ 181 mẫu. Người dùng muốn tự train; không tự khởi động train.
Nếu user báo đã chạy xong thì đọc run thực, giữ DEV/split/holdout và các run cũ.

## Review bằng tool desktop TRAIN bổ sung ngày 16/12/2026

Người dùng muốn tool desktop thay cách sửa HTML. Entry point:
`review_training_supplement.py`; nhấp đúp `Mo_Tool_TRAIN_BoSung.cmd` ở root.
Không buộc người dùng quay lại HTML/JSON. Đọc tiến độ từ
`.../20261216_005417_train_supplement_e1145a/desktop_review/`, không suy chưa
làm chỉ vì candidate JSON frozen còn pending. GUI giữ source và 181 nhãn cũ.

F5/F8 hoặc Save là quyết định người thật; không tự gọi chúng trên lô thật.
Sau đủ review, nút Chốt & ghép là xác nhận nghiệm thu trong GUI, không cần
hỏi lại ở chat. Không tự chạy train khi chỉ được yêu cầu làm tool. Sau chốt,
dùng `approved_fields_v1/train_command.txt` của gói này để lấy đúng input mode.

## Sau tạo lô TRAIN bổ sung ngày 16/12/2026

Gói mới cần xem/duyệt là
`data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/`;
fingerprint `fc3dcb144f2cf6cbad3a7132b4ce71c63ab7531cbcde807e31775de44d33199d`.
100 mẫu TRAIN mới, không yêu cầu duyệt lại 181 record cũ. Nếu được chấp nhận,
ghép thành 252 TRAIN/29 DEV, giữ nguyên từng nhãn DEV và split. Không tự coi
lời yêu cầu chuẩn bị lô là xác nhận các giá trị nhãn mới chưa được người xem.

Dùng `supplement_training_fields.py accept` cho gói này để chỉ xác nhận mẫu
mới và kế thừa metadata review cũ. Sau đó `--approved` của trainer trỏ vào
`.../20261216_005417_train_supplement_e1145a/approved_fields_v1`.
Lệnh đầy đủ trong gói và `docs/TRAIN_FIELD_SUPPLEMENT.md`. Không đưa lại lệnh
trỏ bộ cũ 181 task khi người dùng hỏi lô bổ sung. Hiện chưa train lô mới.
Nếu người dùng đã xác nhận ở hội thoại tiếp theo thì ghép, không hỏi lại.
Phản hồi hiện tại của người dùng là “Tôi sẽ xem/sửa 100 mẫu mới trước”. Chờ
file sửa/xác nhận mới, không diễn giải phản hồi này là đồng ý ghép hoặc train.

## Sau hoàn tất fine-tune field và đối chiếu DEV ngày 15/12/2026

Đã xong gói approved 181 task và run
`results/target_field_finetune_v2/20261215_144301_34be37/` (epoch 5/5).
Đọc `docs/TARGET_FIELD_RESULTS.md`; không nói còn chưa có target fine-tune
hoặc yêu cầu xác nhận/gán lại. GUI nguồn pending được giữ nguyên; căn cứ là
`task_field_packets/20261215_141505_review_2737eb/approved_fields_v1/`.

Neural target chỉ 6/29 record DEV, chưa vượt luật cũ 7/29; nguồn chặt 27/29
nhưng dùng cùng luật hỗ trợ annotation nên có bias. Không lấy điểm đó làm
kết quả PhoBERT thuần/test độc lập. Chưa có cơ sở đổi model ứng dụng.

Nếu tiếp tục nâng neural: tăng field dương TRAIN được người xác nhận từ
nguồn TRAIN đã khóa, giữ 181 quyết định hiện có; không gán lại holdout hay
chỉ tăng epoch trên 22/10/11 mẫu field dương. Giữ DEV cố định và chuẩn bị
test field phù hợp độc lập mới. Các run đang chạy bên dưới đã hoàn tất/dừng.

## Sau người dùng chấp nhận gói field và bắt đầu fine-tune ngày 15/12/2026

Run hiện hành là `results/target_field_finetune_v2/20261215_143543_347e16/`
(head warm-up/LR riêng/focal loss), không phải lịch đầu. Lịch đầu dừng sau
2 epoch vì ba trường đều trống; giữ log và receipt, không coi là complete.
Đợi run v2 complete rồi tái suy luận/chấm DEV bằng `compare_target_field_dev.py`.

Người dùng đã xem và chấp nhận nguyên gói `_review_2737eb` để fine-tune.
`approved_fields_v1/` đã được tạo, không hỏi lại phê duyệt. Run hiện hành
`results/target_field_finetune/20261215_142418_e7c749/`: 152 TRAIN/29 DEV,
5 epoch CPU, 562 cửa sổ, resume checkpoint OTA; chờ run complete rồi kiểm
metric từ checkpoint bằng `compare_target_field_dev.py`. Không tự chạy lại
holdout để chọn tham số. Các mục chờ xác nhận dưới đây là trạng thái cũ.

## Sau chuẩn bị gói field TRAIN/DEV ngày 15/12/2026

Gói cụ thể chờ người xác nhận tại
`data/annotations/task_field_packets/20261215_141505_review_2737eb/`;
fingerprint `7c83d8a647e66d2a32f16c397c3ff55f9b385fe61c0e48954a8c8967e64437e1`.
181 đề xuất=152 TRAIN+29 DEV, gồm 162 ID cũ+19 source DEV bổ sung có mapping;
207 unit âm chỉ dùng auxiliary task-presence, không suy gold field vắng mặt.
Không gán lại holdout hoặc tự chấp nhận nhãn máy. Người dùng đã yêu cầu chuẩn
bị gói rồi fine-tune, nhưng chưa xác nhận các giá trị nhãn vừa được điền.

Sau xác nhận rõ gói hoặc nhận file sửa: chạy `target_field_packet.py accept`
với reviewer/căn cứ thật, không giả thao tác GUI; sau `--check-data` mới chạy
`finetune_target_fields.py` từ checkpoint OTA `20261215_133103_ota_pilot_fde615`.
Trainer/model đã có và được kiểm thử. Xem `docs/TARGET_FIELD_FINETUNE.md`.
Nếu user đã xác nhận ở hội thoại tiếp theo thì thực hiện, không hỏi lại phê
duyệt huấn luyện hoặc yêu cầu nhập lại các trường đã được chấp nhận.
Giữ các run, gold và model nghiệp vụ; không đo lại holdout để chọn cấu hình.

## Sau lượt triển khai/thử E3/E4 ngày 15/12/2026

Đã triển khai và chạy đủ 5 đối chứng tại
`results/task_experiments/20261215_133505_locked_v1/`; đọc
`docs/E3_E4_EXPERIMENTS.md`, không nói còn chưa có extractor/prediction/E4.
Giữ nguyên lock/đầu ra, không chỉnh theo holdout hoặc chọn lại ngưỡng.
Không tự đưa bản PhoBERT thử vào app: E3 record EM=0; E4 hybrid Top-1=21/35
so luật20/35 nhưng macro-F1 thấp hơn. Quote E3 đã là task text gold nên
100% EM task_text của luật không phải khả năng trích ranh giới.

Nếu tiếp tục nâng chất lượng: dùng TRAIN/DEV, tái dùng 272 đề xuất task đã
lưu để hoàn thiện nhãn trường có người xác nhận; không gán lại gold holdout
và không tự nâng đề xuất máy thành target gold. Target unit gold không thay
nhãn trường. Lượt thử external OTA hiện tại chưa phải target field fine-tune.
Mọi lượt đánh giá sau khi phát triển theo lỗi holdout phải công bố là thăm dò
hoặc dùng tập độc lập phù hợp mới. E5 còn 0/24 đủ trang và chưa có matching.

## Sau nghiệm thu gói QC và gold E3/E4 ngày 15/12/2026

Đã được người dùng xác nhận áp gói QC và đã hoàn tất: 61 task chuẩn/2 alias,
15 task sửa trường, QC=0, state revision 64. Không hỏi lại hoặc yêu cầu gán
lại 63 task/1.342 unit. Dùng bản approved
`holdout_labels_v1/task_gold_review_v1/exports/20261215_092650_547535_approved/`
trong lô `20261207_074912_493f94d5`; đọc `docs/TASK_GOLD_E3_E4.md` và
manifest export `approved=true`, không suy chưa nghiệm thu từ cờ draft của
progress state GUI. Không áp lại gói revision 63 hoặc sửa bản approved cũ.

Bước nghiên cứu kế tiếp: cố định extractor/router trên TRAIN/DEV, tạo
prediction thật kèm manifest/log/hash để chấm E3/E4 oracle. Chưa có điểm
E3/E4, không dùng candidate hoặc gold làm prediction. Mẫu số E4 có 35 task
được giao phòng; NVTP chưa có mẫu chủ trì. Giữ các giới hạn này khi báo cáo.
E5 cần rà đủ PDF 24 văn bản (hiện 0/24) và pipeline/matching thực; không tự
xác nhận độ phủ. Các mục gói QC chưa accepted dưới đây là lịch sử.

## Sau kiểm tra review task hoàn tất ngày 15/12/2026

Người dùng đã chốt 63/63 task/phòng; không nói còn chưa review 62 task.
Tuy nhiên chưa khóa task gold vì QC nguồn có 21 cờ: 2 nhóm trùng, 11 cờ
chủ thể (9 trống, 2 sai cụm), 4 thời hạn, 4 sản phẩm. Báo cáo mới nhất ở
`evidence/task_gold_review_checks/20261215_084516_434214_complete_qc/`.

Gói đề xuất sửa trường có span cho 15 task chuẩn, giữ nguyên phòng người
đã chọn và có alias mapping cho 2 bản trùng. Chưa applied/approved: không
tự nâng gói này thành gold hoặc chạy E3/E4 trên dữ liệu chưa xử lý QC. Có
thể dùng tool ở chế độ **Chỉ các mục QC cần xử lý**, nút **Điền đề xuất sửa
trường QC** rồi người duyệt chốt; gộp trùng phải giữ alias/canonical và xác
nhận cùng quyết định phòng. Không sửa unit gold hoặc số đo E1/E2; 3 khác
biệt phạm vi task→unit đã được giữ ở file riêng.

Nếu người dùng chấp nhận gói QC theo lô, áp đúng gói/ràng buộc fingerprint,
giữ snapshot trước sửa và reviewer/provenance của xác nhận thật; không giả
thêm thao tác người. Sau QC mới nghiệm thu gold task/phòng. E5 vẫn cần rà
PDF 24 văn bản và prediction/matching thật; hiện coverage=0/24.

## Review task và phân phòng trong tool mới ngày 15/12/2026

Mở `scripts/review_task_gold.py --reviewer-id <mã người thật>` cho người dùng
rà 62 task đã điền. Không quay lại gán A/B hoặc 1.342 nhãn unit. Phiên riêng
`task_gold_review_v1` tái dùng 11 rà trường, có 10 hint có span, chưa có
quyết định phòng; tiến độ thật đọc `review_task_gold.py --check`.

Người review sửa trường/task, chọn chủ trì/phối hợp hoặc abstain/ngoài cấp
xã, tick xác nhận và chốt chung. Mặc định phân luồng theo cơ cấu ngày
15/12/2026, được sửa; không lấy ngày văn bản cũ thay mốc này. Khóa gold E3/E4
chỉ sau khi các task/phòng/danh mục đã được người chốt; không sinh gold từ
gợi ý hoặc ghi đè unit gold đã khóa. Nếu có khác biệt task → unit, giữ file
unit_label_differences để giải thích phiên bản, không tự sửa E1/E2.

Sau gold mới tạo prediction thật có manifest/log để chấm bằng
`evaluate_task_gold.py`. E5 cần raw-document pipeline, đủ coverage PDF và
matching người bao phủ cả FP/FN, gồm văn bản âm. Không chạy E3–E5 trên
candidate hoặc dùng prediction oracle E3/E4 để báo E5. Hướng dẫn chi tiết
trong `docs/HOLDOUT_WORKBENCH.md`.

## Sau xác nhận hiệu lực chung 5 phòng ngày 15/12/2026

Đã được người dùng xác nhận dùng chung ngày 01/12/2026 như VHXH. Cả
`config/units.json` và bản tương thích `units_DRAFT_REVIEW.json` đã có đủ
5 đơn vị, confirmed=true và valid_from=2026-12-01. Không hỏi lại hiệu lực,
không yêu cầu nộp lại 4 tài liệu cũ, không mô tả cấu hình chính thức còn trống.
Ngày của 4 phòng được ghi là xác nhận hội thoại, không giả là trích trực
tiếp từ tài liệu hay tự điền số quyết định/ngày ban hành.

Tạo phiên mới và chỉ rõ routing_as_of để nạp cấu hình đã xác nhận; phiên cũ
giữ snapshot theo thiết kế. Không tự tạo gold routing, giao việc tự động
hoặc ghi đè danh mục DB nghiệp vụ từ việc xác nhận cấu hình này. Thông tin
“chưa có hiệu lực 4 phòng” ở các mục cũ bên dưới đã được thay thế bởi xác nhận
này. Dùng lại các task đã lưu để tiến tới review phân luồng, không gán lại.

## Sau bổ sung chức năng VHXH ngày 15/12/2026

Đã có đủ 5 nguồn phòng, không yêu cầu cung cấp lại VHXH. Cấu hình tham khảo
V2 trong `config/units_DRAFT_REVIEW.json` đã có VHXH theo QĐ 1870/QĐ-UBND,
ngày 16/11/2026, hiệu lực 01/12/2026; có các nhóm chức năng và guard phối hợp/
loại trừ theo nguồn. Tạo phiên mới để dùng cấu hình mới, giữ snapshot phiên cũ.

`catalog_complete=true` khác với xác nhận hiệu lực toàn bộ danh mục: global
confirmed vẫn false vì 4 bản cũ thiếu metadata ban hành/hiệu lực. Nội dung
4 bản đã được người dùng xác nhận, không hỏi lại hoặc mô tả như chưa có.
Không tự điền cùng ngày hiệu lực VHXH cho cả 5 hoặc thay cấu hình chính thức.
Không cập nhật tự động danh mục DB nghiệp vụ; cấu hình nghiên cứu là luồng
riêng. Bước E4 tiếp theo cần người xác nhận task/đơn vị/căn cứ, không sinh
gold bằng chính gợi ý từ khóa; E1/E2 holdout cũ đã đo phải giữ nguyên.

## Sau đánh giá holdout mới ngày 15/12/2026

Đã chạy E1/E2 theo yêu cầu, run
`results/refresh_holdout/20261215_020705_950f57a3/` hoàn tất và đã tính lại
metric từ prediction. E1 F1=0,3280 (FP=199, FN=10); E2 oracle F1=0,7158
nhưng TN=0, nhận nhầm cả 27 nhiệm vụ ngoài phạm vi. Chỉ số sau hai bước
F1=0,2042, không phải E5. Không thay điểm bằng DEV hoặc chọn lại model/
ngưỡng theo holdout này. Không chạy lại lượt khác để chọn kết quả đẹp.

Phần đã xong: nhãn unit approved + đo E1/E2 có prediction/log/hash; không
yêu cầu gán lại hoặc duyệt lại gói. Dùng kết quả và giới hạn thật khi viết
bài; `docs/HOLDOUT_WORKBENCH.md` có bảng và đường dẫn chứng cứ. Nếu phát
triển tiếp sau khi đã xem lỗi holdout, phải dùng TRAIN/DEV cho thay đổi và
đánh giá trên tập độc lập mới hoặc công bố lượt tiếp theo là thăm dò.

Để tiến tới trích xuất/phân luồng: tái dùng các task/nguồn đã lưu, hoàn thiện
nhãn trường/task và cấu hình chức năng/phạm vi được người xác nhận. Việc
đã khóa nhãn unit không tự phê duyệt task/routing hoặc độ phủ PDF; không
được trình bày kết quả hiện tại thành độ chính xác giao phòng hay E3–E5.

## Sau nghiệm thu nhãn unit holdout ngày 15/12/2026

Người dùng đã duyệt rõ gói `review_packets/20261211_083721_562941/`; bản
`accepted_unit_labels/units_approved.csv` và `approval_manifest.json` đã có
trong gói. Không hỏi lại phê duyệt, không chốt lại 42 mục hoặc 31 đề xuất.
Đọc bản approved riêng để lấy 1.342 nhãn, không suy chưa nghiệm thu chỉ vì
GUI vẫn ghi 11/42. GUI và A/B đã được giữ nguyên có chủ đích.

Khi có yêu cầu đánh giá tiếp: kiểm tra loader dành riêng holdout mới, mapping,
reservation và checkpoint/config đã khóa từ TRAIN/DEV trước khi tạo prediction.
Không dùng script TEST cũ mặc định cho tập mới hoặc chọn ngưỡng/checkpoint
theo nhãn vừa nghiệm thu. Giữ nguyên các run và phép đo đã công bố trước.
Nhãn này chỉ cho cấp unit; task/routing/độ phủ PDF chưa được nghiệm thu, không
được tự gọi là task gold hoặc E5. Xem `docs/HOLDOUT_WORKBENCH.md`.

## Duyệt gói tổng hợp theo yêu cầu giảm thao tác ngày 11/12/2026

Không bắt người dùng quay lại bấm từng mục. Gói
`holdout_adjudication_v1/review_packets/20261211_083721_562941/` giữ 11 quyết
định META01 và đề xuất 31 mục còn lại; `review.html` có nguồn/lý do và nhóm
quy tắc. Người dùng cần xác nhận gói cụ thể trước khi nghiệm thu nhãn unit
bằng `prepare_holdout_review_packet.py --accept-unit-labels ...` với mã thật
và lý do. Yêu cầu chung “triển khai nốt” chưa phải duyệt các đề xuất vừa tạo.

Sau xác nhận, tạo bản unit approved riêng, không sửa A/B hoặc state GUI;
không gọi đó là task gold/E5 và không giả xác nhận đủ trang. Nếu revision
người đã đổi, tạo gói cập nhật giữ quyết định mới thay vì ghi đè. Chi tiết tại
`docs/HOLDOUT_WORKBENCH.md`. Các mục thủ công cũ dưới đây là luồng thay thế,
không được buộc nhập lại khi đã có gói được nghiệm thu.

## Sau B hoàn tất ngày 10/12/2026

Dùng `scripts/adjudicate_holdout.py --adjudicator-id <mã người thật>` để chốt
42 mục: 40 khác nhãn và 2 khác bản ghi task. A/B đủ 1.342 unit, không yêu
cầu gán lại hoặc dùng tool adjudication TRAIN cho holdout. Bản sửa điền theo
A không phải quyết định; nạp A/B cũng chưa chốt. Giữ nguyên snapshot nguồn.

Rà trường của 72 unit dương hợp A/B, tái dùng các mục đã chốt; kiểm tra nguồn
để phân biệt không nêu với bỏ sót chủ thể/thời hạn/sản phẩm. Rà đủ trang 24
văn bản rồi xác nhận độ phủ bằng nút riêng. Xuất draft và nghiệm thu cuối
trước khi khóa gold/đánh giá holdout; không tự xác nhận thay người. Xem
`docs/HOLDOUT_WORKBENCH.md`; tiến độ thật lấy từ `adjudicate_holdout.py --check`.

## Xác nhận mới nhất về nội dung phòng

Người dùng xác nhận nội dung bản chính thức giống 4 tài liệu hiện có.
`units_DRAFT_REVIEW.json` đã ghi `function_content_confirmation` theo hash
cụ thể. Tái dùng, không hỏi lại xác nhận nội dung bốn phòng. Bổ sung VHXH
để hoàn thiện danh mục; metadata số/ngày hiệu lực chưa có thì không tự suy.

## Tái dùng tài liệu phòng đã có

Chỉ còn thiếu tài liệu Phòng Văn hóa – Xã hội theo xác nhận người dùng.
4 file của KT/NVTP/HTDTMT/VP đã kiểm tra tồn tại và đúng hash; tái dùng, không
yêu cầu gửi/nhập lại hoặc mô tả như chưa có tài liệu phòng. Sau khi bổ sung
VHXH, hoàn thiện cấu hình và xác nhận căn cứ/hiệu lực để dùng E4. Trạng thái
units.json trống là chưa áp dụng bản xác nhận, không phải thiếu toàn bộ danh mục.

## Sau khi người A báo xong holdout ngày 09/12/2026

Đã xác minh A đủ 1.342 unit/60 task, QC=0 pending, export hiện hành khớp
state/hash; snapshot A ở `evidence/holdout_annotation_snapshots/annotatorA_20261209_145426_311581/`.
Không bắt gán A lại. B vẫn 0/1.342 và chưa có task. Khi chuyển B, đóng cửa
sổ A đang giữ lock rồi mở `holdout_workbench.py --role B --reviewer-id B`;
dùng người/mã thực riêng, không cho xem task/nhãn A.

QC sau B cần chú ý tất cả trường chủ thể/thời hạn/sản phẩm trong 60 task A
đang trống; chưa suy là nguồn không nêu hoặc nhãn sai. 24 xác nhận rà đủ
trang PDF còn thiếu. Giữ pending các gate này trước gold đầy đủ/E5; không
tự đánh dấu hộ hoặc tính điểm khi chỉ có A. Không trộn lô TRAIN/DEV máy
162 task vào holdout. Quyết định A và bản export đã được giữ lại.

## Ưu tiên theo lựa chọn TRAIN/DEV trước ngày 09/12/2026

Người dùng muốn máy làm đề xuất trước và đã chọn TRAIN/DEV, giữ holdout
độc lập. Lô hiện hành `task_proposals_train_dev/20261209_140614_732214_7e523a`
có 162 đề xuất chính điền sẵn từ 116 unit dương. 207 unit âm dùng lại gold
cũ; 110 đề xuất luật mâu thuẫn giữ riêng, không yêu cầu nhập lại nhãn âm.
Dùng `propose_train_dev_tasks.py --review-batch <lô> --reviewer-id META01`
để kiểm tra/sửa/xác nhận. Không giả reviewer hoặc approved cho task máy;
không nhập đề xuất vào holdout, không tự mở TEST hoặc dùng draft tính điểm.
Không ép người dùng trở lại quy trình form task trắng. Hướng dẫn và scope
lấy mẫu unit (chưa đủ toàn văn) ở `docs/TRAIN_DEV_TASK_PROPOSALS.md`.

## Ưu tiên dùng workbench tích hợp ngày 09/12/2026

Người dùng không muốn qua nhiều vòng gán thủ công trước task-level. Đã có
`scripts/holdout_workbench.py --role A --reviewer-id META01`, mở mặc định tab
gán nhiệm vụ ngay. Dùng cùng luồng QC và task; không yêu cầu xong 258 QC rồi
gán 0/1 riêng rồi nhập task lại. Nhãn đoạn suy từ task người xác nhận; âm
tính chốt bằng F5 hoặc batch có xác nhận nguồn. QC theo nhóm phải xem mọi
vị trí/ngữ cảnh đã chọn; không auto gán theo text trùng.

Tiến độ phiên mới xem `holdout_workbench.py --role A --check`, không dùng
CSV A/B cũ làm tiến độ phiên dẫn xuất. Gán B bằng role/mã riêng, không xem
task/nhãn A. Export draft chứa unit labels + task/evidence + mapping, tái
dùng khi đối soát và nghiệm thu; chưa chạy model/đánh giá holdout hoặc tự
ghi tasks_gold. Giữ nguyên TRAIN, model và bộ holdout gốc. Hướng dẫn:
`docs/HOLDOUT_WORKBENCH.md`.

## Ưu tiên holdout sau chuẩn bị ngày 09/12/2026

24 metadata đã đồng bộ vào manifest/review tổng có backup, không yêu cầu
người dùng nhập lại. Đã có `holdout_labels_v1/` trong lô refresh: 24 tài liệu,
19 nhóm, đủ 1.342 unit/mapping, A/B nhãn trống và context. 258 unit cần QC
phân đoạn, checklist trang nguồn/độ phủ chưa chốt. Giữ nguyên ID/member và
mọi âm tính hợp lệ; không loại/ghép chỉ vì ngắn. Rà nguồn và ghi quyết định
phân đoạn trước khi khóa gold. A/B gán độc lập, không xem prediction model;
chỉ dùng `annotate_units.py` với context holdout của đúng lô. Chưa dùng tool
đối soát TRAIN để duyệt holdout (guard TRAIN của tool đó phải giữ nguyên).

Dùng `scripts/prepare_holdout_labels.py --check` để xem tiến độ. Không chạy
lại --prepare để ghi đè. Bộ này là nhãn unit E1/E2, chưa là tasks_gold E3–E5.
Cặp 20 nằm ngoài holdout vẫn chờ nguồn; 11 cặp liên quan holdout đã chốt.
Chưa chạy model/đánh giá holdout. TRAIN 287/gold/split/model cũ không đổi;
metadata corpus có receipt chuyển tiếp hợp lệ, không coi đó là hỏng nhãn TRAIN.
Lần train 287 đã hoàn tất ở run `20261208_150506_approved_train_dev_e16259`;
ưu tiên hoàn thiện gold holdout trước khi mở đánh giá độc lập.

## Ưu tiên sau approved TRAIN ngày 08/12/2026

120 mới và bộ ghép 287 unit đã được người dùng phê duyệt rõ và đã khóa tại
`data/annotations/research_refresh/20261207_074912_493f94d5/approved_train_v1/`.
Không hỏi lại phê duyệt, không gán lại nhãn. Dùng `approval_manifest.json`,
`train_combined_units_approved.csv`, mapping và context JSONL của bộ này cho
lần huấn luyện tiếp theo khi được yêu cầu. Trainer đã hỗ trợ `--approved-train`
và `--check-data`; phải truyền thư mục approved_train_v1 để nạp 287 thay vì
167 mặc định. Kiểm tra thật đã đạt 287 TRAIN/36 DEV; lệnh ở tài liệu refresh.
Giữ nguyên DEV/TEST/gold/split cũ, reservation holdout và checkpoint ứng dụng;
chưa chạy train/evaluate mới. Kiểm chứng bằng `scripts/freeze_refresh_train.py --check`.
Metadata/group holdout đã được người duyệt xử lý trong biểu riêng, chưa apply
manifest hoặc khóa holdout gold; cặp 20 vẫn chờ khôi phục nguồn ngoài holdout.

## Ưu tiên sau hoàn tất đối soát TRAIN ngày 08/12/2026

29/29 đã được người dùng chốt và kiểm tra khớp audit. Đã có bản tổng hợp cụ
thể `train_refresh_reviewed_candidate.csv`/manifest trong lô: 120 unit,
0/0=76, 1/0=15, 1/1=29; trạng thái chưa approved và chưa được dùng train.
Chờ xác nhận nghiệm thu cuối của người dùng; sau đó tạo phiên bản approved
riêng và tái dùng 167 nhãn cũ thành 287 TRAIN, giữ nguyên gold/split cũ.
Không yêu cầu gán lại 91 nhãn đồng thuận hoặc 29 quyết định đã lưu.

## Ưu tiên sau QC TRAIN ngày 08/12/2026

A/B TRAIN refresh đều đủ 120/120; QC có 91 đồng thuận và 29 bất đồng.
Mở `scripts/adjudicate_batch.py --batch data/annotations/research_refresh/20261207_074912_493f94d5`
để người duyệt chốt 29 hàng với lý do. Dùng hàng đợi `train_refresh_adjudication.csv`
trong lô, không dùng đầu ra gold batch 01. Không gán lại 167 nhãn cũ/91 hàng
đồng thuận và không tự duyệt gold; sau đối soát mới nghiệm thu lô TRAIN.
Holdout tiếp tục giữ riêng; metadata đã chốt vẫn chưa apply vào manifest.

## Ưu tiên sau chốt metadata holdout ngày 08/12/2026

Người dùng đã chốt đủ 24 metadata trong biểu recovered; không yêu cầu điền
lại. Dùng `scripts/review_near_duplicates.py` để người dùng duyệt 20 cặp;
quyết định lưu ở `near_duplicate_decisions.csv`, snapshot cũ giữ nguyên.
Cặp số 20 thiếu cả hai nguồn và nằm ngoài holdout; không tự chốt hoặc bỏ cặp.
Xem `docs/NEAR_DUPLICATE_REVIEW_TOOL.md`. Sau review, đối soát quyết định với
family, xử lý nguồn còn thiếu theo phạm vi và áp dụng metadata có backup
trước khi khóa holdout; không coi tool này đã đóng băng split hay tạo gold.

## Ưu tiên lô refresh đã chuẩn bị ngày 07/12/2026

Metadata đã có phần lớn trong biểu review; không yêu cầu người dùng điền lại.
Dùng `holdout_metadata_gui_recovered.csv` (đã khôi phục 5 trường dùng chung
cho 24 ứng viên) để chốt ngày/nhóm/phê duyệt; 13 hàng có gợi ý ngày. Manifest
chính chỉ phản ánh phần đã apply, không phải toàn bộ thông tin người dùng đã lưu.

1. Đọc `docs/TRAIN_HOLDOUT_REFRESH.md`; tiếp tục đúng lô
   `data/annotations/research_refresh/20261207_074912_493f94d5/`, không chọn lại.
2. Cần người dùng xác nhận metadata của 24 ứng viên holdout và 20 cặp gần trùng.
   Chưa coi holdout là độc lập/đủ điều kiện; không tự điền quyền dùng hoặc family.
3. TRAIN bổ sung dùng `train_refresh_annotatorA.csv` và B, nhãn trống; reuse 167
   nhãn cũ. Chỉ train sau khi QC/người duyệt xác nhận phần mới, không coi heuristic
   chọn mẫu là nhãn. Giữ nguyên ID/mapping và các split/gold cũ.
4. Reservation chặn đưa 24 văn bản này vào phát triển/AI; chưa mở nhãn holdout
   để chọn model. Mọi thông tin mới về nguồn hoặc phê duyệt phải có người cung cấp.

## Ưu tiên sau đánh giá TEST ngày 07/12/2026

1. Đọc `docs/PHOBERT_HELDOUT_TEST.md`: TEST đã được mở sau khi khóa phương án
   2 tầng epoch 2. E1 TEST F1=0,5217; E2 oracle=0,8182 nhưng TN=0; không tuyên bố
   chất lượng cao từ điểm DEV hoặc F1 E2 riêng lẻ.
2. Dùng đúng số đo/giới hạn trong bài; không sửa số để đạt chất lượng mong muốn,
   không đổi checkpoint/ngưỡng theo TEST rồi báo như kiểm thử độc lập.
3. Nếu tiếp tục phát triển từ lỗi TEST, chuẩn bị holdout mới độc lập hoặc ghi rõ
   kết quả tiếp theo chỉ là thăm dò. Giữ nguyên gold/split/run đã có.
4. E3/E4/E5 còn thiếu task gold và cấu hình phòng được xác nhận; chỉ chuẩn bị
   dữ liệu đề xuất để người có quyền kiểm tra, không tự gán gold/routing.

Các mục cũ bên dưới là bàn giao lịch sử, không thay thế trạng thái mới này.

## Ưu tiên hiện tại sau khi khóa pilot v1 (19/11/2026)

Pilot v1 đã hoàn tất và được snapshot. Không tạo lại/ghi đè pilot. Công việc kế tiếp theo thứ tự:

1. Hoàn thiện `family_id`, nguồn/quyền dùng, mức truy cập và ẩn danh cho tài liệu dự kiến đưa vào gold.
2. Thiết kế/sinh annotation units toàn corpus có mapping về `segment_id`; không chọn trực tiếp từ 27.973 block thô.
3. QC unit quá ngắn, bảng, OCR và thứ tự đọc trên mẫu đa dạng.
4. Chỉ sau khi các quality gate đạt mới tạo lô mở rộng đầu tiên theo `docs/GOLD_EXPANSION_PLAN.md`.
5. PAP_NER/OTA chỉ dùng chuyển giao ngoài; không trộn vào gold/test nội bộ.

Các mục bàn giao ban đầu dưới đây được giữ làm lịch sử, không thay thế trạng thái mới.

## Yêu cầu đầu tiên (chỉ kiểm tra, không sửa dữ liệu)

**Mục tiêu:** Đánh giá mức sẵn sàng của dự án trên Windows và thiết kế an toàn cho lô gán nhãn thử.

1. Đọc đầy đủ: `AGENTS.md`, `docs/CODEX_PROJECT_CONTEXT.md`, `docs/CODEX_CURRENT_STATUS.md`, `README.md`, `docs/ANNOTATION_GUIDE.md` và `scripts/workflow.py`.
2. Kiểm tra trên đĩa `data/processed/candidate_segments.csv` (khi có) để xác nhận 17 văn bản, 1.315 đoạn và các vị trí nguồn; nếu không có file hoặc khác với trạng thái bàn giao thì báo rõ.
3. Kiểm tra `data/processed/documents_manifest.csv` với các trường `family_id`, `doc_date`, `doc_type`, `source_url_or_archive`, `permission_basis`, `access_level`, `anonymized`.
4. Kiểm tra tệp PDF số 5 / trang 3 có thực sự cần OCR hay chỉ là trang trắng. Nếu không có tệp gốc hoặc chưa đủ phương tiện đọc trang, nói rõ không thể xác minh.
5. Kiểm tra `prepare-annotations` đang hành xử thế nào, có nguy cơ đè `segments_gold.csv` không; không chạy nếu chưa được yêu cầu.
6. Đề xuất **bản thiết kế chọn mẫu pilot 50–100 đoạn** có nhiệm vụ/không có nhiệm vụ, nguồn đa dạng, các đoạn dài/ngắn và trường hợp nhiều phòng; không gán nhãn gold bằng máy rồi coi là sự thật.
7. Lập bảng ngắn `đã có / thiếu / bước tới / file cần chỉnh`, hỏi/đề nghị một hành động duy nhất để người dùng triển khai.

**Đầu ra lần đầu:** báo cáo rà soát ngắn gọn bằng tiếng Việt, không thay đổi file.

## Sau khi được phép lập trình

Ưu tiên các sửa đổi nhỏ, có test:
1. Thêm công cụ kiểm tra chất lượng CSV và xuất bảng tổng hợp dưới `results/` mà không đụng file gốc.
2. Nếu cần, bổ sung OCR kiểm tra **một trang được chọn** và so sánh text gốc/OCR trước khi quyết định nhập lại; tuyệt đối không đổi 1.315 `segment_id` đã có nếu không lập ánh xạ.
3. Thêm công cụ lựa chọn pilot có seed cố định, lưu `segment_id`/`document_id`/`source_location`/đoạn nguồn và cột gán nhãn trống; tuyệt đối không điền `approved` thay con người.
4. Chuẩn bị 2 bản biểu gán nhãn cho A/B cùng những `segment_id`, hỗ trợ QC và thống nhất nhãn.
5. Tạo `tasks_gold` từ nhãn đã xác nhận, có cơ chế liên kết nguồn; bảo toàn danh sách nhiệm vụ âm tính.
6. Sau khi dataset gold sẵn sàng, lập test unit/fixture giả rõ ràng, rồi chạy baseline E1/E2/E4 trên dev; không chạy test trước thời điểm khóa mô hình.

## Điều kiện báo hoàn thành

Bất kỳ công việc nào được thông báo là hoàn tất phải ghi rõ: file đã tạo/sửa, lệnh đã chạy, kiểm thử đã thực hiện, số liệu thật quan sát được và hạn chế còn tồn tại. Không điền chỉ số từ ví dụ giả lập vào bài báo.
