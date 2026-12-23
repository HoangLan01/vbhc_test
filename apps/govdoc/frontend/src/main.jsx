import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import "./operations.css";
import "./polish.css";

const roleNames = {
  admin: "Quản trị",
  clerk: "Văn thư cơ quan",
  department_clerk: "Văn thư phòng",
  manager: "Trưởng phòng",
  staff: "Chuyên viên",
};
const statuses = {
  draft: "Chờ giao đơn vị",
  awaiting_receipt: "Chờ văn thư phòng nhận",
  dispatched: "Chờ phân công",
  assigned: "Đã giao chuyên viên",
  in_progress: "Đang xử lý",
  submitted: "Chờ nghiệm thu",
  returned: "Cần bổ sung",
  completed: "Hoàn thành",
  cancelled: "Đã hủy",
};
const events = {
  document_received: "Tiếp nhận văn bản",
  analysis_requested: "Đề xuất danh sách công việc",
  routing_suggested: "Máy gợi ý đơn vị xử lý",
  task_created: "Thêm công việc",
  task_updated: "Cập nhật nội dung",
  task_dispatched: "Chuyển đơn vị xử lý",
  task_receive: "Văn thư phòng đã nhận nhiệm vụ",
  task_assigned: "Phân công chuyên viên",
  task_start: "Bắt đầu xử lý",
  task_submit: "Báo cáo hoàn thành",
  task_approve: "Nghiệm thu",
  task_return: "Yêu cầu bổ sung",
  task_recall: "Thu hồi công việc",
  task_cancel: "Hủy công việc",
  reanalysis_requested: "Phân tích lại văn bản",
  bulk_dispatch_confirmed: "Xác nhận chuyển phòng hàng loạt",
};
// Các bước của phân tích nền, hiển thị cho cán bộ theo dõi.
const phases = {
  queued: "Đang xếp hàng chờ xử lý",
  starting: "Đang khởi động",
  waiting_model: "Chờ mô hình sẵn sàng",
  loading_detector: "Nạp mô hình nhận diện nhiệm vụ",
  detection: "Nhận diện nhiệm vụ trong văn bản",
  loading_extractor: "Nạp mô hình trích xuất",
  extraction: "Trích xuất nội dung, thời hạn, sản phẩm",
  routing: "Gợi ý phòng xử lý theo chức năng",
  saving: "Lưu kết quả",
  done: "Hoàn tất",
};
const steps = [
  ["Nhận diện", ["queued", "starting", "waiting_model", "loading_detector", "detection"]],
  ["Trích xuất", ["loading_extractor", "extraction"]],
  ["Gợi ý phòng", ["routing"]],
  ["Lưu kết quả", ["saving", "done"]],
];
function jobPercent(job) {
  const f = job.total ? job.done / job.total : 0;
  const base = {
    queued: 2, starting: 3, waiting_model: 4, loading_detector: 6,
    loading_extractor: 58, routing: 92, saving: 97, done: 100,
  };
  if (job.phase === "detection") return 8 + f * 47;
  if (job.phase === "extraction") return 60 + f * 30;
  return base[job.phase] ?? 5;
}
const isActive = (job) => job && ["queued", "running"].includes(job.status);
const hasSuggestion = (t) =>
  Boolean(t.routing_suggestion && !t.routing_suggestion.abstain && t.routing_suggestion.proposed_department_id);
let csrf = "";
async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  // Máy chủ lỗi có thể trả HTML; không để lỗi phân tích JSON che mất thông báo.
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && path !== "/login")
      window.dispatchEvent(new Event("session-expired"));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Kiểm tra thông tin và các trường bắt buộc.",
    );
  }
  return data;
}
function Icon({ name, size = 19 }) {
  const paths = {
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </>
    ),
    file: (
      <>
        <path d="M14 2H5v20h14V7Z" />
        <path d="M14 2v6h5M8 12h8M8 16h8" />
      </>
    ),
    check: (
      <>
        <rect x="3" y="4" width="18" height="17" rx="2" />
        <path d="m7 12 3 3 7-7" />
      </>
    ),
    building: (
      <>
        <path d="M4 22V3h16v19M8 7h2m4 0h2M8 11h2m4 0h2M8 15h2m4 0h2M10 22v-4h4v4" />
      </>
    ),
    users: (
      <>
        <circle cx="9" cy="8" r="3" />
        <path d="M3 21v-3a6 6 0 0 1 12 0v3m1-16a3 3 0 0 1 0 6m2 3a5 5 0 0 1 3 5v2" />
      </>
    ),
    plus: <path d="M12 4v16M4 12h16" />,
    clock: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v6l4 2" />
      </>
    ),
    logout: (
      <>
        <path d="M10 3H3v18h7m4-14 5 5-5 5M8 12h11" />
      </>
    ),
    search: (
      <>
        <circle cx="10" cy="10" r="7" />
        <path d="m15 15 6 6" />
      </>
    ),
    spark: (
      <>
        <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6" />
      </>
    ),
    route: (
      <>
        <circle cx="6" cy="6" r="2.5" />
        <circle cx="18" cy="18" r="2.5" />
        <path d="M8.5 6H15a3 3 0 0 1 0 6H9a3 3 0 0 0 0 6h6.5" />
      </>
    ),
    refresh: (
      <>
        <path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7" />
      </>
    ),
    alert: (
      <>
        <path d="M12 3 2 20h20Z" />
        <path d="M12 10v4M12 17h.01" />
      </>
    ),
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] || paths.file}
    </svg>
  );
}
const Badge = ({ status, children }) => (
  <span
    className={
      "badge " +
      (status === "completed"
        ? "ok"
        : ["draft", "awaiting_receipt", "submitted", "returned"].includes(status)
          ? "warn"
          : "")
    }
  >
    {children || statuses[status]}
  </span>
);
const emptyTask = {
  title: "",
  content: "",
  source_actor: "",
  deadline_raw: "",
  due_date: "",
  deliverable: "",
  source_quote: "",
  source_location: "",
};

function Login({ onLogin, notify }) {
  const [setup, setSetup] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    api("/setup")
      .then((r) => setSetup(r.needs_setup))
      .catch((e) => setError(e.message));
  }, []);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(
        await api(
          setup ? "/setup" : "/login",
          "POST",
          Object.fromEntries(new FormData(e.target)),
        ),
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth">
      <section className="auth-story">
        <div className="brand">
          SF<span>2026</span>
        </div>
        <p className="eyebrow">ĐIỀU HÀNH VĂN BẢN & CÔNG VIỆC</p>
        <h1>
          Đúng việc.
          <br />
          Rõ người.
          <br />
          Theo sát tiến độ.
        </h1>
        <p>
          Không gian làm việc chung để tiếp nhận văn bản, điều phối nhiệm vụ và
          theo dõi kết quả xử lý của từng đơn vị.
        </p>
        <div className="story-line">
          <span>Văn thư tiếp nhận</span>
          <span>Phòng điều phối</span>
          <span>Chuyên viên xử lý</span>
        </div>
        <p className="local-label">
          Hệ thống vận hành · Dữ liệu lưu tại máy chủ cục bộ
        </p>
      </section>
      <section className="auth-panel">
        <form className="login-card" onSubmit={submit}>
          <p className="eyebrow">CHÀO MỪNG TRỞ LẠI</p>
          <h2>{setup ? "Khởi tạo hệ thống" : "Đăng nhập"}</h2>
          <p className="muted">
            {setup
              ? "Tạo tài khoản quản trị đầu tiên để bắt đầu sử dụng."
              : "Đăng nhập bằng tài khoản cơ quan đã cấp."}
          </p>
          <label>
            Tên đăng nhập
            <input
              name="username"
              required
              minLength="3"
              pattern="[a-zA-Z0-9_.-]+"
              autoComplete="username"
            />
          </label>
          <label>
            Mật khẩu
            <input
              name="password"
              required
              type="password"
              minLength="12"
              maxLength="128"
              autoComplete={setup ? "new-password" : "current-password"}
            />
          </label>
          <p className="muted small">Mật khẩu ít nhất 12 ký tự.</p>
          <button className="primary" disabled={busy}>
            {busy
              ? "Đang kết nối…"
              : setup
                ? "Tạo quản trị & bắt đầu"
                : "Đăng nhập hệ thống"}
          </button>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
        </form>
      </section>
    </main>
  );
}

function Modal({ title, onClose, children, wide = false }) {
  useEffect(() => {
    const escape = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [onClose]);
  return (
    <div
      className="modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={"modal " + (wide ? "modal-wide" : "")}
      >
        <div className="heading">
          <h2>{title}</h2>
          <button type="button" className="subtle" onClick={onClose}>
            Đóng
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}
function Intake({ onClose, onSuccess, run }) {
  const [busy, setBusy] = useState(false),
    [research, setResearch] = useState(false);
  useEffect(() => {
    api("/ai/status").then((status) => setResearch(status.pipeline === "research_trial")).catch(() => {});
  }, []);
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.target),
      file = form.get("file");
    setBusy(true);
    await run(async () => {
      if (!file?.size || file.size > 20000000)
        throw new Error("Chọn PDF, DOCX hoặc TXT tối đa 20 MB.");
      const content = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(",")[1]);
        reader.onerror = () => reject(new Error("Không đọc được tài liệu."));
        reader.readAsDataURL(file);
      });
      const payload = Object.fromEntries(
        [...form].filter(([k]) => !["file", "ocr", "auto_analyze"].includes(k)),
      );
      const result = await api("/documents", "POST", {
        ...payload,
        filename: file.name,
        content_base64: content,
        ocr: form.has("ocr"),
        auto_analyze: form.has("auto_analyze"),
        background: true,
      });
      await onSuccess(result);
      onClose();
    });
    setBusy(false);
  }
  return (
    <Modal title="Tiếp nhận văn bản đến" onClose={onClose}>
      <form onSubmit={submit}>
        <label>
          Trích yếu văn bản
          <input
            name="title"
            required
            maxLength="500"
            placeholder="Nhập trích yếu để tìm và theo dõi văn bản"
          />
        </label>
        <div className="field-grid">
          <label>
            Số, ký hiệu
            <input name="number" maxLength="100" />
          </label>
          <label>
            Ngày ban hành
            <input name="issued_date" type="date" />
          </label>
        </div>
        <label>
          Cơ quan ban hành
          <input name="issuer" maxLength="300" />
        </label>
        <label>
          Độ khẩn
          <select name="urgency">
            <option value="normal">Bình thường</option>
            <option value="urgent">Khẩn</option>
            <option value="very_urgent">Hỏa tốc</option>
          </select>
        </label>
        <label className="file-drop">
          <Icon name="file" size={28} /> Tài liệu đính kèm
          <input name="file" type="file" accept=".pdf,.docx,.txt" required />
          <small>PDF, DOCX, TXT · Tối đa 20 MB</small>
        </label>
        <label className="check">
          <input name="ocr" type="checkbox" />
          Đọc nội dung bằng OCR khi tài liệu PDF là bản scan
        </label>
        {research && (
          <label className="check highlight-check">
            <input name="auto_analyze" type="checkbox" defaultChecked />
            <span>
              <strong>Tự nhận diện nhiệm vụ và gợi ý phòng xử lý</strong>
              <small>Chạy nền sau khi tải lên; bạn có thể tiếp tục làm việc và theo dõi tiến độ.</small>
            </span>
          </label>
        )}
        <button className="primary wide" disabled={busy}>
          {busy ? "Đang tải văn bản lên…" : "Tiếp nhận văn bản"}
        </button>
      </form>
    </Modal>
  );
}

function TaskEditor({ task, onSave, onClose, busy }) {
  const data = task || emptyTask;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSave(Object.fromEntries(new FormData(e.target)));
      }}
    >
      <label>
        Tên công việc
        <input
          name="title"
          required
          maxLength="300"
          defaultValue={data.title}
        />
      </label>
      <label>
        Nội dung cần thực hiện
        <textarea
          rows="4"
          name="content"
          required
          maxLength="20000"
          defaultValue={data.content}
        />
      </label>
      <div className="field-grid">
        <label>
          Hạn xử lý
          <input name="due_date" type="date" defaultValue={data.due_date} />
        </label>
        <label>
          Sản phẩm / kết quả cần có
          <input name="deliverable" defaultValue={data.deliverable} />
        </label>
      </div>
      <label>
        Chủ thể được nêu trong văn bản
        <input name="source_actor" defaultValue={data.source_actor} />
      </label>
      <details>
        <summary>Tham chiếu nội dung văn bản</summary>
        <label>
          Thời hạn nguyên văn
          <input name="deadline_raw" defaultValue={data.deadline_raw} />
        </label>
        <label>
          Vị trí trong văn bản
          <input name="source_location" defaultValue={data.source_location} />
        </label>
        <label>
          Trích đoạn nguồn
          <textarea name="source_quote" defaultValue={data.source_quote} />
        </label>
      </details>
      <div className="actions">
        <button className="primary" disabled={busy}>
          {task ? "Lưu nội dung công việc" : "Thêm công việc"}
        </button>
        <button className="subtle" type="button" onClick={onClose}>
          Đóng
        </button>
      </div>
    </form>
  );
}

function RoutingAdvice({ taskId, savedSuggestion, onSelect, run }) {
  const [requested, setResult] = useState(null),
    [busy, setBusy] = useState(false);
  const result = requested || savedSuggestion;
  async function suggest() {
    setBusy(true);
    await run(async () =>
      setResult(
        await api("/tasks/" + taskId + "/routing-suggestions", "POST", {}),
      ),
    );
    setBusy(false);
  }
  return (
    <div>
      <button
        type="button"
        className="subtle"
        disabled={busy}
        onClick={suggest}
      >
        {result ? "Tính lại gợi ý đơn vị" : "Tham khảo gợi ý đơn vị"}
      </button>
      {result && (
        <div className="routing-advice">
          <p className="muted small">
            {result.abstain
              ? "Chưa đủ căn cứ để đề xuất duy nhất một phòng."
              : "Có ứng viên phù hợp chức năng đã khai báo."}{" "}
            Quyết định chuyển phòng do bạn thực hiện.
            {result.missing_unit_ids?.length > 0 &&
              ` Cần khai báo phòng có mã ${result.missing_unit_ids.join(", ")}, căn cứ và thời gian hiệu lực trước khi dùng gợi ý.`}
            {result.score_type &&
              " Điểm là độ tương đồng, không phải xác suất; ngưỡng chưa được đánh giá trên dữ liệu phân luồng đích."}
          </p>
          {result.candidates.map((c) => (
            <div className="candidate" key={c.department_id}>
              <strong>{c.name}</strong>
              <p>
                {result.score_type
                  ? `Tương đồng: ${c.score.toFixed(3)}`
                  : `Phù hợp: ${c.matched_terms.join(", ")}`}
              </p>
              <small>Căn cứ: {c.authority}</small>
              <div className="actions">
                <button
                  type="button"
                  className="subtle"
                  onClick={() =>
                    onSelect(c.department_id, result.suggestion_id)
                  }
                >
                  Chọn đơn vị này
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function MachineProposal({ taskId, run }) {
  const [proposal, setProposal] = useState(null),
    [busy, setBusy] = useState(false),
    [loaded, setLoaded] = useState(false);
  async function load() {
    setBusy(true);
    await run(async () => {
      setProposal(await api("/tasks/" + taskId + "/machine-proposal"));
      setLoaded(true);
    });
    setBusy(false);
  }
  return (
    <details>
      <summary>Đề xuất ban đầu của máy</summary>
      {!loaded && <button className="subtle" disabled={busy} onClick={load}>
        {busy ? "Đang đọc đề xuất…" : "Xem đề xuất đã lưu"}
      </button>}
      {loaded && !proposal && <p className="muted small">Phiên cũ chưa có liên kết đề xuất riêng theo công việc.</p>}
      {proposal && <>
        <p className="muted small">Bản gốc trước các lần sửa, cần cán bộ kiểm tra và quyết định.</p>
        <dl className="task-info">
          {[["Nội dung", proposal.task.content], ["Chủ thể trong nguồn", proposal.task.source_actor],
            ["Thời hạn nguyên văn", proposal.task.deadline_raw], ["Sản phẩm", proposal.task.deliverable],
            ["Vai trò trong nguồn", proposal.prediction?.actor_role],
            ["Vị trí nguồn", proposal.task.source_location]].map(([label, value]) =>
            <div key={label}><dt>{label}</dt><dd>{value || "Không trích được"}</dd></div>)}
        </dl>
        <blockquote>{proposal.task.source_quote}</blockquote>
        <small>Thời điểm: {new Date(proposal.created_at).toLocaleString("vi-VN")}</small>
      </>}
    </details>
  );
}

function AnalysisProgress({ job, onRetry, busy }) {
  if (!job || job.status === "none" || job.status === "completed") return null;
  if (job.status === "failed")
    return (
      <div className="progress-card failed" role="alert">
        <div className="progress-head">
          <Icon name="alert" />
          <div>
            <strong>Phân tích tự động chưa thành công</strong>
            <p>{job.error}</p>
          </div>
        </div>
        <p className="muted small">
          Văn bản đã được lưu. Bạn có thể thử lại, hoặc tạo và giao công việc thủ công.
        </p>
        {onRetry && (
          <button className="subtle" disabled={busy} onClick={onRetry}>
            <Icon name="refresh" size={16} /> Thử phân tích lại
          </button>
        )}
      </div>
    );
  const percent = Math.round(jobPercent(job));
  const current = steps.findIndex(([, keys]) => keys.includes(job.phase));
  return (
    <div className="progress-card" role="status" aria-live="polite">
      <div className="progress-head">
        <span className="pulse" aria-hidden="true" />
        <div>
          <strong>{job.reanalyze ? "Đang phân tích lại văn bản" : "Đang nhận diện nhiệm vụ"}</strong>
          <p>
            {phases[job.phase] || "Đang xử lý"}
            {job.total > 0 && ["detection", "extraction"].includes(job.phase) &&
              ` · ${job.done}/${job.total} ${job.phase === "detection" ? "đoạn" : "việc"}`}
            {job.queue_ahead > 0 && ` · ${job.queue_ahead} văn bản đang chờ trước`}
          </p>
        </div>
        <span className="progress-value">{percent}%</span>
      </div>
      <div className="progress-track" aria-hidden="true">
        <div className="progress-bar" style={{ width: percent + "%" }} />
      </div>
      <ol className="progress-steps">
        {steps.map(([label], i) => (
          <li key={label} className={i < current ? "done" : i === current ? "current" : ""}>
            {label}
          </li>
        ))}
      </ol>
      <p className="muted small">
        Bạn có thể rời trang này; kết quả sẽ hiện khi xử lý xong.
      </p>
    </div>
  );
}

function BulkReview({ doc, departments, onClose, onChanged, onOpenTask, run }) {
  const drafts = doc.tasks.filter((t) => t.status === "draft");
  const key = drafts.map((t) => t.id + ":" + (t.routing_suggestion?.suggestion_id || "")).join("|");
  const [selected, setSelected] = useState(() => new Set(drafts.filter(hasSuggestion).map((t) => t.id))),
    [note, setNote] = useState("Cán bộ đã xem và xác nhận phòng do hệ thống gợi ý."),
    [reason, setReason] = useState(""),
    [confirmCancel, setConfirmCancel] = useState(false),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    setSelected(new Set(drafts.filter(hasSuggestion).map((t) => t.id)));
    setConfirmCancel(false);
  }, [key]);
  const chosen = drafts.filter((t) => selected.has(t.id));
  const dispatchable = chosen.filter(hasSuggestion);
  const missing = drafts.filter((t) => !t.routing_suggestion).length;
  const name = (id) => departments.find((d) => d.id === id)?.name || "Phòng chưa khai báo";
  function toggle(id) {
    setConfirmCancel(false);
    setSelected((s) => {
      const next = new Set(s);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }
  async function act(fn) {
    setBusy(true);
    await run(fn);
    setBusy(false);
  }
  const dispatch = () =>
    act(async () => {
      const result = await api("/documents/" + doc.id + "/dispatch-suggested", "POST", {
        note: note.trim(),
        items: dispatchable.map((t) => ({
          task_id: t.id,
          version: t.version,
          suggestion_id: t.routing_suggestion.suggestion_id,
          department_id: t.routing_suggestion.proposed_department_id,
        })),
      });
      await onChanged(`Đã chuyển ${result.dispatched} công việc đến phòng được gợi ý.`);
    });
  const cancel = () =>
    act(async () => {
      const result = await api("/documents/" + doc.id + "/tasks/cancel", "POST", {
        note: reason.trim(),
        items: chosen.map((t) => ({ task_id: t.id, version: t.version })),
      });
      setReason("");
      await onChanged(`Đã hủy ${result.cancelled} công việc thừa (vẫn lưu trong lịch sử).`);
    });
  const suggest = () =>
    act(async () => {
      const result = await api("/documents/" + doc.id + "/routing-suggestions", "POST", {});
      await onChanged(
        `Đã tính gợi ý cho ${result.suggested} công việc: ${result.routed} có phòng phù hợp, ${result.abstained} cần chọn thủ công.`,
      );
    });
  return (
    <Modal title="Duyệt và chuyển phòng hàng loạt" onClose={onClose} wide>
      <p className="muted small">
        Máy chỉ gợi ý và có thể sai. Hãy rà soát từng dòng; chỉ những việc được chọn và có
        đúng một phòng gợi ý mới được chuyển. Mọi thao tác đều được ghi lịch sử theo tài khoản của bạn.
      </p>
      <div className="review-toolbar">
        <button className="subtle" disabled={busy} onClick={() => setSelected(new Set(drafts.filter(hasSuggestion).map((t) => t.id)))}>
          Chọn việc có gợi ý
        </button>
        <button className="subtle" disabled={busy} onClick={() => setSelected(new Set(drafts.map((t) => t.id)))}>
          Chọn tất cả
        </button>
        <button className="subtle" disabled={busy} onClick={() => setSelected(new Set())}>
          Bỏ chọn
        </button>
        {missing > 0 && (
          <button className="subtle" disabled={busy} onClick={suggest}>
            <Icon name="route" size={16} /> Tính gợi ý cho {missing} việc chưa có
          </button>
        )}
      </div>
      <div className="review-list">
        {drafts.map((t) => {
          const s = t.routing_suggestion;
          return (
            <label key={t.id} className={"review-row " + (selected.has(t.id) ? "selected" : "")}>
              <input type="checkbox" checked={selected.has(t.id)} onChange={() => toggle(t.id)} />
              <span className="review-main">
                <strong>{t.title}</strong>
                <small>{t.source_location || "Công việc tạo thủ công"}{t.due_date && " · Hạn " + t.due_date}</small>
              </span>
              <span className="review-side">
                {hasSuggestion(t) ? (
                  <span className="chip ok">{name(s.proposed_department_id)}</span>
                ) : s ? (
                  <span className="chip warn">Cần chọn thủ công</span>
                ) : (
                  <span className="chip">Chưa có gợi ý</span>
                )}
                <button type="button" className="link-button" onClick={(e) => { e.preventDefault(); onOpenTask(t.id); }}>
                  Xem chi tiết
                </button>
              </span>
            </label>
          );
        })}
        {!drafts.length && (
          <div className="empty compact">
            <Icon name="check" size={32} />
            <h3>Không còn công việc chờ giao</h3>
          </div>
        )}
      </div>
      {drafts.length > 0 && (
        <div className="review-actions">
          <section>
            <h3>Chuyển phòng theo gợi ý</h3>
            <label>
              Ý kiến xác nhận
              <input value={note} maxLength="4000" onChange={(e) => setNote(e.target.value)} />
            </label>
            {chosen.length > dispatchable.length && (
              <p className="muted small">
                {chosen.length - dispatchable.length} việc đã chọn chưa có phòng gợi ý duy nhất sẽ không được chuyển.
              </p>
            )}
            <button className="primary" disabled={busy || !dispatchable.length || !note.trim()} onClick={dispatch}>
              <Icon name="route" size={16} /> Chuyển {dispatchable.length} việc đến phòng gợi ý
            </button>
          </section>
          <section>
            <h3>Hủy việc thừa</h3>
            <label>
              Lý do hủy
              <input value={reason} maxLength="4000" placeholder="Ví dụ: đoạn căn cứ, không phải nhiệm vụ"
                onChange={(e) => { setReason(e.target.value); setConfirmCancel(false); }} />
            </label>
            {confirmCancel ? (
              <div className="actions">
                <button className="danger" disabled={busy} onClick={cancel}>
                  Xác nhận hủy {chosen.length} việc
                </button>
                <button className="subtle" disabled={busy} onClick={() => setConfirmCancel(false)}>
                  Thôi
                </button>
              </div>
            ) : (
              <button className="danger" disabled={busy || !chosen.length || !reason.trim()} onClick={() => setConfirmCancel(true)}>
                Hủy {chosen.length} việc đã chọn
              </button>
            )}
          </section>
        </div>
      )}
    </Modal>
  );
}

function Reanalyze({ doc, onClose, onStart, busy }) {
  const [reason, setReason] = useState("");
  const replaced = doc.tasks.filter((t) => t.status === "draft" && t.origin === "machine_proposal" && t.version === 1).length;
  const kept = doc.tasks.filter((t) => t.status !== "cancelled").length - replaced;
  return (
    <Modal title="Phân tích lại văn bản" onClose={onClose}>
      <p>Hệ thống chạy lại nhận diện nhiệm vụ và gợi ý phòng bằng mô hình hiện tại.</p>
      <ul className="plain-list">
        <li><strong>{replaced}</strong> việc nháp do máy tạo, chưa ai sửa, sẽ được thay (hủy và vẫn lưu lịch sử).</li>
        <li><strong>{kept}</strong> việc đã sửa, đã chuyển phòng hoặc tạo thủ công được giữ nguyên; không tạo lại việc trùng nguồn.</li>
        <li>Việc bạn đã hủy thủ công sẽ không bị máy tạo lại.</li>
        <li>Kết quả lần phân tích trước vẫn được lưu để đối chiếu.</li>
      </ul>
      <label>
        Lý do phân tích lại
        <textarea value={reason} maxLength="4000" placeholder="Ví dụ: cập nhật mô hình nhận diện mới"
          onChange={(e) => setReason(e.target.value)} />
      </label>
      <div className="actions">
        <button className="primary" disabled={busy || !reason.trim()} onClick={() => onStart(reason.trim())}>
          <Icon name="refresh" size={16} /> Bắt đầu phân tích lại
        </button>
        <button className="subtle" onClick={onClose}>Đóng</button>
      </div>
    </Modal>
  );
}

function DocumentDetail({
  doc,
  load,
  onBack,
  departments,
  people,
  user,
  run,
  notify,
}) {
  const [selected, setSelected] = useState(doc.opened_task_id || doc.tasks[0]?.id || ""),
    [modal, setModal] = useState(""),
    [tab, setTab] = useState("text"),
    [history, setHistory] = useState([]),
    [busy, setBusy] = useState(false),
    [note, setNote] = useState(""),
    [department, setDepartment] = useState(""),
    [suggestionId, setSuggestionId] = useState(""),
    [assignee, setAssignee] = useState(""),
    [job, setJob] = useState(doc.analysis_job);
  const central = ["admin", "clerk"].includes(user.role),
    task = doc.tasks.find((t) => t.id === selected) || doc.tasks[0];
  const running = isActive(job);
  const drafts = doc.tasks.filter((t) => t.status === "draft");
  const draftSuggested = drafts.filter(hasSuggestion).length;
  useEffect(() => {
    setJob(doc.analysis_job);
  }, [doc.analysis_job?.id, doc.analysis_job?.status]);
  // Theo dõi job nền; khi xong thì tải lại văn bản và báo kết quả.
  useEffect(() => {
    if (!running) return;
    let stopped = false,
      timer;
    const tick = async () => {
      try {
        const next = await api("/documents/" + doc.id + "/analysis-job");
        if (stopped) return;
        setJob(next);
        if (next.status === "completed") {
          const r = next.result;
          await load(doc.id);
          notify(
            r.routing_error ||
              `Đã nhận diện ${r.created_tasks} công việc, ${r.routed_suggestions} việc có phòng gợi ý` +
                (r.replaced_tasks ? `, thay ${r.replaced_tasks} việc nháp cũ` : "") + ".",
            Boolean(r.routing_error),
          );
          return;
        }
        if (next.status === "failed" || next.status === "none") {
          if (next.status === "failed") notify(next.error, true);
          return;
        }
      } catch {
        // Lỗi mạng tạm thời: thử lại ở nhịp sau.
      }
      if (!stopped) timer = setTimeout(tick, 1000);
    };
    timer = setTimeout(tick, 700);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [running, doc.id]);
  const savedSuggestion = task?.routing_suggestion;
  const suggestedDepartment = !savedSuggestion?.abstain && savedSuggestion?.proposed_department_id || "";
  const savedSuggestionId = savedSuggestion?.suggestion_id || "";
  const confirmsProposal = Boolean(suggestedDepartment && department === suggestedDepartment && suggestionId === savedSuggestionId);
  useEffect(() => {
    setNote("");
    setDepartment(suggestedDepartment);
    setSuggestionId(suggestedDepartment ? savedSuggestionId : "");
    setAssignee("");
  }, [task?.id, task?.version, suggestedDepartment, savedSuggestionId]);
  async function change(path, payload) {
    setBusy(true);
    await run(async () => {
      await api(path, "POST", payload);
      setNote("");
      await load(doc.id);
      notify("Đã cập nhật công việc.");
    });
    setBusy(false);
  }
  async function saveTask(data) {
    setBusy(true);
    await run(async () => {
      const result = await api(
        task && modal === "edit"
          ? "/tasks/" + task.id
          : "/documents/" + doc.id + "/tasks",
        modal === "edit" ? "PUT" : "POST",
        { ...data, ...(modal === "edit" ? { version: task.version } : {}) },
      );
      setModal("");
      await load(doc.id);
      if (result.id) setSelected(result.id);
      notify("Đã lưu công việc.");
    });
    setBusy(false);
  }
  async function analyze(reanalyze = false, reason = "") {
    setBusy(true);
    await run(async () => {
      setJob(await api("/documents/" + doc.id + "/analysis-job", "POST", { reanalyze, note: reason }));
      setModal("");
    });
    setBusy(false);
  }
  async function changed(message) {
    await load(doc.id);
    notify(message);
  }
  const canAssign =
    task?.status === "dispatched" && (central || user.role === "manager");
  const canReceive = task?.status === "awaiting_receipt" && user.role === "department_clerk";
  const worker = task?.assignee_id === user.id;
  const actionButtons = task
    ? [
        ...((task.status === "assigned" || task.status === "returned") && worker
          ? [["start", "Bắt đầu xử lý"]]
          : []),
        ...(task.status === "in_progress" && worker
          ? [["submit", "Báo cáo hoàn thành"]]
          : []),
        ...(task.status === "submitted" && (central || user.role === "manager")
          ? [
              ["approve", "Nghiệm thu hoàn thành"],
              ["return", "Yêu cầu bổ sung"],
            ]
          : []),
      ]
    : [];
  return (
    <section className="page">
      <button className="subtle" onClick={onBack}>
        Về danh sách văn bản
      </button>
      <div className="heading detail-heading">
        <div>
          <p className="eyebrow">VĂN BẢN ĐẾN · {doc.number || "CHƯA CÓ SỐ"}</p>
          <h1>{doc.title}</h1>
          <p className="muted small">
            {doc.issuer || "Chưa ghi cơ quan ban hành"} ·{" "}
            {doc.issued_date || "Chưa ghi ngày ban hành"}
          </p>
        </div>
        <a
          className="button subtle"
          target="_blank"
          rel="noopener"
          href={"/api/documents/" + doc.id + "/source"}
        >
          Mở tài liệu đính kèm
        </a>
      </div>
      {doc.parse_error && <div className="notice">{doc.parse_error}</div>}
      <div className="workspace">
        <section className="panel source-panel">
          <div className="panel-heading">
            <h2>Nội dung văn bản</h2>
            <Badge>{doc.filename.split(".").pop().toUpperCase()}</Badge>
          </div>
          <div className="source-tabs">
            <button
              className={"tab " + (tab === "text" ? "active" : "")}
              onClick={() => setTab("text")}
            >
              Nội dung đã đọc
            </button>
            <button
              className={"tab " + (tab === "original" ? "active" : "")}
              onClick={() => setTab("original")}
            >
              Bản gốc
            </button>
          </div>
          {tab === "text" ? (
            <div className="source-segments">
              {doc.blocks.length ? (
                doc.blocks.map((b, i) => (
                  <article className="document-block" key={i}>
                    <small>{b.location}</small>
                    <p>{b.text}</p>
                  </article>
                ))
              ) : (
                <div className="empty">
                  <Icon name="file" size={36} />
                  <h3>Xem tài liệu đính kèm</h3>
                  <p>
                    Chưa có nội dung tự động. Bạn vẫn có thể tạo và giao công
                    việc từ bản gốc.
                  </p>
                </div>
              )}
            </div>
          ) : (
            <iframe
              title="Bản nguồn văn bản"
              src={"/api/documents/" + doc.id + "/source"}
            />
          )}
        </section>
        <section className="task-column">
          <div className="task-toolbar">
            <h2>
              Công việc từ văn bản (
              {doc.tasks.filter((t) => t.status !== "cancelled").length})
            </h2>
            {central && (
              <>
                {doc.analysis ? (
                  <button
                    className="subtle"
                    disabled={busy || running || !doc.blocks.length}
                    onClick={() => setModal("reanalyze")}
                  >
                    <Icon name="refresh" size={16} />
                    Phân tích lại
                  </button>
                ) : (
                  <button
                    className="subtle"
                    disabled={busy || running || !doc.blocks.length}
                    onClick={() => analyze()}
                  >
                    <Icon name="spark" size={16} />
                    {running ? "Đang phân tích…" : "Nhận diện công việc"}
                  </button>
                )}
                <button className="primary" onClick={() => setModal("new")}>
                  <Icon name="plus" size={16} />
                  Thêm công việc
                </button>
              </>
            )}
          </div>
          {central && (
            <AnalysisProgress
              job={job}
              busy={busy}
              onRetry={!doc.analysis && doc.blocks.length ? () => analyze() : null}
            />
          )}
          {central && drafts.length > 0 && (
            <div className="dispatch-strip">
              <div>
                <strong>{drafts.length} việc chờ giao đơn vị</strong>
                <span>
                  {draftSuggested} việc có phòng gợi ý · {drafts.length - draftSuggested} việc cần chọn thủ công
                </span>
              </div>
              <button className="primary" disabled={running} onClick={() => setModal("review")}>
                <Icon name="route" size={16} />
                Duyệt & chuyển phòng
              </button>
            </div>
          )}
          {doc.analysis && central && (
            <p className="muted small ai-note">
              {doc.analysis.method === "phobert_structured_span_v2_trial"
                ? "Nhận diện và trích trường bằng PhoBERT; các trường có thể thiếu hoặc sai. "
                : doc.analysis.method.startsWith("phobert") &&
                "PhoBERT hỗ trợ nhận diện nhiệm vụ thuộc cấp xã; trường thông tin vẫn lấy bằng luật có nguồn. "}
              Danh sách tự động cần được kiểm tra trước khi giao.
              {doc.analysis.runs > 1 && ` Đã phân tích ${doc.analysis.runs} lần.`}
            </p>
          )}
          <div className="task-list">
            {doc.tasks.map((t) => (
              <button
                key={t.id}
                onClick={() => setSelected(t.id)}
                className={
                  "task-card task-card-button " +
                  (task?.id === t.id ? "active " : "") +
                  (t.status === "cancelled" ? "is-cancelled" : "")
                }
              >
                <div>
                  <strong>{t.title}</strong>
                  <div className="card-meta">
                    <Badge status={t.status} />
                    {t.status === "draft" && central && (
                      hasSuggestion(t) ? (
                        <span className="chip ok">
                          Gợi ý: {departments.find((d) => d.id === t.routing_suggestion.proposed_department_id)?.name || "—"}
                        </span>
                      ) : t.routing_suggestion ? (
                        <span className="chip warn">Cần chọn phòng</span>
                      ) : null
                    )}
                    {t.status !== "draft" && t.department_name && <span>{t.department_name}</span>}
                    {t.due_date && <span>Hạn: {t.due_date}</span>}
                  </div>
                </div>
              </button>
            ))}
            {!doc.tasks.length && (
              <div className="panel empty">
                <Icon name={running ? "spark" : "check"} size={38} />
                <h3>{running ? "Đang nhận diện công việc…" : "Chưa có công việc"}</h3>
                <p>
                  {running
                    ? "Danh sách công việc và phòng gợi ý sẽ hiện ở đây khi phân tích xong."
                    : central
                      ? "Nhận diện tự động hoặc tạo công việc cần triển khai từ nội dung văn bản."
                      : "Công việc sẽ xuất hiện khi được phân công."}
                </p>
              </div>
            )}
          </div>
          {task && (
            <section className="panel editor">
              <div className="heading">
                <h2>{task.title}</h2>
                <Badge status={task.status} />
              </div>
              <p className="task-content">{task.content}</p>
              <dl className="task-info">
                <div>
                  <dt>Đơn vị xử lý</dt>
                  <dd>{task.department_name || "Chưa chuyển đơn vị"}</dd>
                </div>
                <div>
                  <dt>Người thực hiện</dt>
                  <dd>{task.assignee_name || "Chưa phân công"}</dd>
                </div>
                <div>
                  <dt>Hạn xử lý</dt>
                  <dd>{task.due_date || "Chưa đặt thời hạn"}</dd>
                </div>
                <div>
                  <dt>Kết quả cần có</dt>
                  <dd>{task.deliverable || "Chưa ghi"}</dd>
                </div>
                {task.source_actor && (
                  <div>
                    <dt>Chủ thể trong nguồn</dt>
                    <dd>{task.source_actor}</dd>
                  </div>
                )}
              </dl>
              {task.source_quote && (
                <details>
                  <summary>Tham chiếu văn bản · {task.source_location}</summary>
                  <blockquote>{task.source_quote}</blockquote>
                </details>
              )}
              {task.origin === "machine_proposal" && (
                <MachineProposal key={task.id} taskId={task.id} run={run} />
              )}
              {central && task.status === "draft" && (
                <div className="actions">
                  <button className="subtle" onClick={() => setModal("edit")}>
                    Sửa nội dung
                  </button>
                </div>
              )}
              {task.status === "draft" && central && (
                <>
                  <hr />
                  <RoutingAdvice
                    key={task.id + task.version}
                    taskId={task.id}
                    savedSuggestion={savedSuggestion}
                    onSelect={(id, suggestion) => {
                      setDepartment(id);
                      setSuggestionId(suggestion || "");
                    }}
                    run={run}
                  />
                  <h3>Chuyển đơn vị chủ trì</h3>
                  <label>
                    Đơn vị xử lý
                    <select
                      value={department}
                      onChange={(e) => {
                        setDepartment(e.target.value);
                        setSuggestionId("");
                      }}
                    >
                      <option value="">Chọn đơn vị</option>
                      {departments
                        .filter((d) => d.active)
                        .map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name}
                          </option>
                        ))}
                    </select>
                  </label>
                  {!departments.length && (
                    <p className="muted small">
                      Quản trị cần khai báo phòng ban trước khi giao việc.
                    </p>
                  )}
                </>
              )}
              {canAssign && (
                <>
                  <hr />
                  <h3>Phân công chuyên viên</h3>
                  <label>
                    Người thực hiện
                    <select
                      value={assignee}
                      onChange={(e) => setAssignee(e.target.value)}
                    >
                      <option value="">Chọn chuyên viên trong phòng</option>
                      {people
                        .filter(
                          (p) =>
                            p.role === "staff" &&
                            p.department_id === task.department_id &&
                            p.active,
                        )
                        .map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.display_name}
                          </option>
                        ))}
                    </select>
                  </label>
                </>
              )}
              {task.status !== "cancelled" && task.status !== "completed" &&
                (user.role !== "department_clerk" || canReceive) && (
                <label>
                  Ý kiến xử lý / kết quả thực hiện
                  <textarea
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Ghi nội dung chỉ đạo, kết quả hoặc lý do xử lý…"
                  />
                </label>
              )}
              <div className="actions">
                {canReceive && (
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => change("/tasks/" + task.id + "/transition", {
                      version: task.version,
                      action: "receive",
                      note: note.trim() || "Văn thư phòng xác nhận đã nhận nhiệm vụ.",
                    })}
                  >
                    Xác nhận nhận nhiệm vụ
                  </button>
                )}
                {central && task.status === "draft" && (
                  <button
                    className="primary"
                    disabled={busy || !department || (!confirmsProposal && !note.trim())}
                    onClick={() =>
                      change("/tasks/" + task.id + "/dispatch", {
                        version: task.version,
                        department_id: department,
                        suggestion_id: suggestionId,
                        note: note.trim() || "Cán bộ xác nhận phòng do hệ thống đề xuất.",
                      })
                    }
                  >
                    Chuyển phòng xử lý
                  </button>
                )}
                {canAssign && (
                  <button
                    className="primary"
                    disabled={busy || !assignee || !note.trim()}
                    onClick={() =>
                      change("/tasks/" + task.id + "/assign", {
                        version: task.version,
                        user_id: Number(assignee),
                        note,
                      })
                    }
                  >
                    Giao chuyên viên
                  </button>
                )}
                {actionButtons.map(([action, label]) => (
                  <button
                    className="primary"
                    key={action}
                    disabled={busy || !note.trim()}
                    onClick={() =>
                      change("/tasks/" + task.id + "/transition", {
                        version: task.version,
                        action,
                        note,
                      })
                    }
                  >
                    {label}
                  </button>
                ))}
                {central &&
                  !["draft", "completed", "cancelled"].includes(
                    task.status,
                  ) && (
                    <button
                      className="subtle"
                      disabled={busy || !note.trim()}
                      onClick={() =>
                        change("/tasks/" + task.id + "/transition", {
                          version: task.version,
                          action: "recall",
                          note,
                        })
                      }
                    >
                      Thu hồi để điều chỉnh
                    </button>
                  )}
                {central &&
                  !["completed", "cancelled"].includes(task.status) && (
                    <button
                      className="danger"
                      disabled={busy || !note.trim()}
                      onClick={() =>
                        change("/tasks/" + task.id + "/transition", {
                          version: task.version,
                          action: "cancel",
                          note,
                        })
                      }
                    >
                      Hủy công việc
                    </button>
                  )}
              </div>
            </section>
          )}
        </section>
      </div>
      <section className="panel history-panel">
        <div className="panel-heading">
          <h2>Lịch sử xử lý văn bản</h2>
          <button
            className="subtle"
            onClick={() =>
              run(async () =>
                setHistory(await api("/documents/" + doc.id + "/history")),
              )
            }
          >
            Xem lịch sử
          </button>
        </div>
        <div className="audit">
          {history.length ? (
            history.map((e) => (
              <div className="audit-entry" key={e.id}>
                <strong>{events[e.action] || e.action}</strong> · {e.actor_name}
                <small>{new Date(e.created_at).toLocaleString("vi-VN")}</small>
                {e.note && <p>{e.note}</p>}
              </div>
            ))
          ) : (
            <p className="muted">
              Xem các lần tiếp nhận, giao việc, báo cáo kết quả và nghiệm thu.
            </p>
          )}
        </div>
      </section>
      {modal === "review" && (
        <BulkReview
          doc={doc}
          departments={departments}
          run={run}
          onClose={() => setModal("")}
          onChanged={changed}
          onOpenTask={(id) => {
            setSelected(id);
            setModal("");
          }}
        />
      )}
      {modal === "reanalyze" && (
        <Reanalyze
          doc={doc}
          busy={busy}
          onClose={() => setModal("")}
          onStart={(reason) => analyze(true, reason)}
        />
      )}
      {(modal === "new" || modal === "edit") && (
        <Modal
          title={
            modal === "new"
              ? "Thêm công việc từ văn bản"
              : "Điều chỉnh nội dung công việc"
          }
          onClose={() => setModal("")}
        >
          <TaskEditor
            key={modal + task?.id}
            task={modal === "edit" ? task : null}
            busy={busy}
            onClose={() => setModal("")}
            onSave={saveTask}
          />
        </Modal>
      )}
    </section>
  );
}

function App() {
  const [user, setUser] = useState(null),
    [loading, setLoading] = useState(true),
    [page, setPage] = useState("overview"),
    [dashboard, setDashboard] = useState({}),
    [documents, setDocuments] = useState([]),
    [tasks, setTasks] = useState([]),
    [departments, setDepartments] = useState([]),
    [people, setPeople] = useState([]),
    [doc, setDoc] = useState(null),
    [intake, setIntake] = useState(false),
    [toast, setToast] = useState(null),
    [search, setSearch] = useState(""),
    [filter, setFilter] = useState("");
  const central = ["admin", "clerk"].includes(user?.role);
  function notify(message, error = false) {
    setToast({ message, error });
  }
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(null), 6500);
      return () => clearTimeout(timer);
    }
  }, [toast]);
  async function run(fn) {
    try {
      return await fn();
    } catch (e) {
      notify(e.message, true);
      return null;
    }
  }
  async function refresh() {
    const [d, docs, t, deps, p] = await Promise.all([
      api("/dashboard"),
      api("/documents"),
      api("/tasks"),
      api("/departments"),
      api("/users"),
    ]);
    setDashboard(d);
    setDocuments(docs);
    setTasks(t);
    setDepartments(deps);
    setPeople(p);
  }
  function login(data) {
    csrf = data.csrf;
    setUser(data.user);
    setPage("overview");
  }
  useEffect(() => {
    api("/me")
      .then(login)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => {
    const expire = () => {
      csrf = "";
      setUser(null);
      setDoc(null);
    };
    window.addEventListener("session-expired", expire);
    return () => window.removeEventListener("session-expired", expire);
  }, []);
  useEffect(() => {
    if (user) run(refresh);
  }, [user]);
  async function loadDoc(id, taskId) {
    const result = await api("/documents/" + id);
    setDoc((previous) => ({ ...result, opened_task_id: taskId || (previous?.id === id ? previous.opened_task_id : "") }));
    setPage("detail");
    await refresh();
  }
  function navigate(p, status = "") {
    setPage(p);
    setSearch("");
    setFilter(status);
    run(refresh);
  }
  async function createDepartment(e) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.target)),
      form = e.target;
    await run(async () => {
      await api("/departments", "POST", data);
      form.reset();
      await refresh();
      notify("Đã thêm đơn vị vào hệ thống.");
    });
  }
  async function createUser(e) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.target)),
      form = e.target;
    await run(async () => {
      await api("/users", "POST", data);
      form.reset();
      await refresh();
      notify("Đã cấp tài khoản người dùng.");
    });
  }
  if (loading) return <div className="loading">Đang kết nối hệ thống…</div>;
  if (!user)
    return (
      <>
        <Login onLogin={login} notify={notify} />
        {toast && (
          <div className="toast error-toast" role="alert">
            {toast.message}
          </div>
        )}
      </>
    );
  const nav = [
    ["overview", "grid", "Tổng quan"],
    ["documents", "file", "Văn bản đến"],
    [
      "tasks",
      "check",
      user.role === "staff" ? "Công việc của tôi" : "Theo dõi công việc",
    ],
    ...(user.role === "admin"
      ? [
          ["departments", "building", "Cơ cấu đơn vị"],
          ["users", "users", "Người dùng"],
        ]
      : []),
  ];
  const title = {
    overview: "Tổng quan điều hành",
    documents: "Văn bản đến",
    tasks: user.role === "staff" ? "Công việc của tôi" : "Theo dõi công việc",
    departments: "Cơ cấu đơn vị",
    users: "Quản lý người dùng",
    detail: "Chi tiết văn bản",
  }[page];
  const documentRows = documents.filter((d) =>
    (d.title + " " + d.number + " " + d.issuer)
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  const taskRows = tasks.filter(
    (t) =>
      (
        t.title +
        " " +
        (t.assignee_name || "") +
        " " +
        (t.department_name || "")
      )
        .toLowerCase()
        .includes(search.toLowerCase()) &&
      (!filter || t.status === filter),
  );
  function documentTable(rows) {
    return (
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Trích yếu / Số văn bản</th>
              <th>Cơ quan ban hành</th>
              <th>Công việc</th>
              <th>Tiến độ</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.id}>
                <td>
                  <strong>{d.title}</strong>
                  <small>
                    {d.number || "Chưa có số"} ·{" "}
                    {d.issued_date || "Chưa ghi ngày"}
                    {d.urgency !== "normal"
                      ? " · " + (d.urgency === "urgent" ? "Khẩn" : "Hỏa tốc")
                      : ""}
                  </small>
                </td>
                <td>{d.issuer || "—"}</td>
                <td>{d.task_count}</td>
                <td>
                  {isActive({ status: d.analysis_status }) ? (
                    <span className="chip live">
                      <span className="pulse small" aria-hidden="true" /> Đang phân tích
                    </span>
                  ) : (
                  <Badge
                    status={
                      d.task_count && d.completed === d.task_count
                        ? "completed"
                        : d.pending
                          ? "draft"
                          : "in_progress"
                    }
                  >
                    {d.task_count
                      ? d.completed + "/" + d.task_count + " hoàn thành"
                      : "Chưa lập công việc"}
                  </Badge>
                  )}
                </td>
                <td>
                  <button
                    className="subtle"
                    onClick={() => run(() => loadDoc(d.id))}
                  >
                    Mở văn bản
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && (
          <div className="empty">
            <Icon name="file" size={38} />
            <h3>Chưa có văn bản</h3>
            <p>
              {central
                ? "Tiếp nhận văn bản để bắt đầu điều phối công việc."
                : "Văn bản sẽ xuất hiện khi có nhiệm vụ thuộc phạm vi xử lý của bạn."}
            </p>
          </div>
        )}
      </div>
    );
  }
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          SF<span>2026</span>
        </div>
        <p className="sidebar-caption">ĐIỀU HÀNH VĂN BẢN</p>
        <nav aria-label="Điều hướng chính">
          {nav.map(([p, icon, label]) => (
            <button
              key={p}
              className={
                "nav " +
                (page === p || (p === "documents" && page === "detail")
                  ? "active"
                  : "")
              }
              onClick={() => navigate(p)}
            >
              <Icon name={icon} />
              <span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className="local-badge">Hệ thống vận hành</span>
          <div className="identity">
            <div className="avatar">{user.display_name[0]}</div>
            <div>
              <strong>{user.display_name}</strong>
              <small>{roleNames[user.role]}</small>
            </div>
          </div>
          <button
            className="logout-button"
            onClick={() =>
              run(async () => {
                await api("/logout", "POST", {});
                csrf = "";
                setUser(null);
                setDoc(null);
              })
            }
          >
            <Icon name="logout" />
            Đăng xuất
          </button>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <div>
            <span className="eyebrow">KHÔNG GIAN LÀM VIỆC</span>
            <p>{title}</p>
          </div>
          <div className="top-right">
            <span className="muted small">
              {new Date().toLocaleDateString("vi-VN")}
            </span>
            <Badge>{roleNames[user.role]}</Badge>
          </div>
        </header>
        {page === "detail" && doc ? (
          <DocumentDetail
            key={doc.id + (doc.opened_task_id || "")}
            doc={doc}
            load={loadDoc}
            onBack={() => navigate("documents")}
            departments={departments}
            people={people}
            user={user}
            run={run}
            notify={notify}
          />
        ) : (
          <section className="page">
            <div className="heading">
              <div>
                <p className="eyebrow">
                  {page === "overview"
                    ? "TÌNH HÌNH XỬ LÝ"
                    : page === "departments" || page === "users"
                      ? "QUẢN TRỊ HỆ THỐNG"
                      : "THEO DÕI & ĐIỀU PHỐI"}
                </p>
                <h1>{title}</h1>
                <p className="muted">
                  {page === "overview"
                    ? "Nắm tiến độ công việc, chủ động xử lý các nhiệm vụ cần quan tâm."
                    : page === "documents"
                      ? "Tiếp nhận, tra cứu và tổ chức xử lý văn bản đến."
                      : page === "tasks"
                        ? "Công việc, thời hạn và người chịu trách nhiệm trong cùng một nơi."
                        : page === "departments"
                          ? "Khai báo các đơn vị thực tế để điều phối công việc."
                          : "Cấp tài khoản và phân quyền theo vị trí công tác."}
                </p>
              </div>
              {central && ["overview", "documents"].includes(page) && (
                <button className="primary" onClick={() => setIntake(true)}>
                  <Icon name="plus" />
                  Tiếp nhận văn bản
                </button>
              )}
            </div>
            {page === "overview" && (
              <>
                <div className="stats overview-stats">
                  {[
                    ["Văn bản đến", dashboard.documents, "file"],
                    ["Đang xử lý", dashboard.in_progress, "clock"],
                    ["Chờ nghiệm thu", dashboard.submitted, "check"],
                    ["Quá hạn", dashboard.overdue, "clock"],
                  ].map(([label, count, icon], i) => (
                    <div className={"stat tone-" + i} key={label}>
                      <span>
                        <span className="stat-icon"><Icon name={icon} /></span>
                        {label}
                      </span>
                      <strong>{count ?? 0}</strong>
                      <small>
                        {label === "Quá hạn"
                          ? "Chưa hoàn thành sau hạn xử lý"
                          : "Trong phạm vi được phép xem"}
                      </small>
                    </div>
                  ))}
                </div>
                <div className="overview-banner">
                  <div>
                    <h2>{user.role === "department_clerk" ? "Nhiệm vụ chờ phòng nhận" : "Công việc cần được điều phối"}</h2>
                    <p>{user.role === "department_clerk"
                      ? `${dashboard.awaiting_receipt || 0} nhiệm vụ chờ bạn xác nhận đã nhận.`
                      : `${dashboard.pending || 0} công việc đang chờ giao, nhận, phân công hoặc bắt đầu xử lý.`}</p>
                  </div>
                  <button className="subtle" onClick={() => navigate("tasks", user.role === "department_clerk" ? "awaiting_receipt" : "")}>
                    {user.role === "department_clerk" ? "Xem nhiệm vụ chờ nhận" : "Xem công việc"}
                  </button>
                </div>
                <section className="panel">
                  <div className="panel-heading">
                    <h2>Văn bản tiếp nhận gần đây</h2>
                    <button
                      className="subtle"
                      onClick={() => navigate("documents")}
                    >
                      Xem tất cả
                    </button>
                  </div>
                  {documentTable(documents.slice(0, 6))}
                </section>
              </>
            )}
            {page === "documents" && (
              <section className="panel">
                <div className="panel-heading">
                  <h2>Danh sách văn bản ({documents.length})</h2>
                  <div className="search-box">
                    <Icon name="search" />
                    <input
                      aria-label="Tìm văn bản"
                      placeholder="Tìm trích yếu, số, cơ quan…"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                    />
                  </div>
                  <button className="subtle" onClick={() => run(refresh)}>
                    Làm mới
                  </button>
                </div>
                {documentTable(documentRows)}
              </section>
            )}
            {page === "tasks" && (
              <section className="panel">
                <div className="panel-heading">
                  <h2>Danh sách công việc</h2>
                  <input
                    aria-label="Tìm công việc"
                    placeholder="Tìm công việc, phòng, người xử lý…"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                  <select
                    aria-label="Lọc trạng thái"
                    className="filter-select"
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                  >
                    <option value="">Tất cả trạng thái</option>
                    {Object.entries(statuses).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Công việc / Văn bản</th>
                        <th>Phòng / Người thực hiện</th>
                        <th>Hạn xử lý</th>
                        <th>Trạng thái</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      {taskRows.map((t) => (
                        <tr key={t.id}>
                          <td>
                            <strong>{t.title}</strong>
                            <small>
                              {t.document_number || t.document_title}
                            </small>
                          </td>
                          <td>
                            {t.department_name || "Chưa chuyển phòng"}
                            <small>{t.assignee_name || "Chưa phân công"}</small>
                          </td>
                          <td>{t.due_date || "—"}</td>
                          <td>
                            <Badge status={t.status} />
                          </td>
                          <td>
                            <button
                              className="subtle"
                              onClick={() => run(() => loadDoc(t.document_id, t.id))}
                            >
                              {user.role === "department_clerk" ? "Mở nhiệm vụ" : "Xử lý"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!taskRows.length && (
                    <div className="empty">
                      <h3>Chưa có công việc phù hợp</h3>
                      <p>Công việc được hiển thị theo quyền của tài khoản.</p>
                    </div>
                  )}
                </div>
              </section>
            )}
            {page === "departments" && (
              <div className="users-layout">
                <section className="panel">
                  <div className="panel-heading">
                    <h2>Đơn vị đang quản lý ({departments.length})</h2>
                  </div>
                  {departments.map((d) => (
                    <article className="department-row" key={d.id}>
                      <div className="department-icon">
                        <Icon name="building" size={24} />
                      </div>
                      <div>
                        <strong>{d.name}</strong>
                        <small>{d.code}</small>
                        <p className="muted small">
                          {d.functions || "Chưa bổ sung mô tả chức năng"}
                        </p>
                        {d.authority && (
                          <p className="muted small">Căn cứ: {d.authority}</p>
                        )}
                      </div>
                    </article>
                  ))}
                  {!departments.length && (
                    <div className="empty">
                      <h3>Khai báo cơ cấu cơ quan</h3>
                      <p>
                        Thêm các phòng ban thực tế trước khi cấp tài khoản và
                        giao việc.
                      </p>
                    </div>
                  )}
                </section>
                <form className="panel form-panel" onSubmit={createDepartment}>
                  <h2>Thêm đơn vị</h2>
                  <label>
                    Mã đơn vị
                    <input
                      name="code"
                      required
                      pattern="[A-Za-z0-9_-]+"
                      maxLength="32"
                    />
                  </label>
                  <label>
                    Tên đơn vị
                    <input name="name" required maxLength="200" />
                  </label>
                  <label>
                    Chức năng, lĩnh vực xử lý
                    <textarea name="functions" />
                  </label>
                  <label>
                    Căn cứ chức năng
                    <input name="authority" />
                  </label>
                  <div className="field-grid">
                    <label>
                      Hiệu lực từ
                      <input name="valid_from" type="date" />
                    </label>
                    <label>
                      Hiệu lực đến
                      <input name="valid_to" type="date" />
                    </label>
                  </div>
                  <button className="primary">Thêm đơn vị</button>
                </form>
              </div>
            )}
            {page === "users" && (
              <div className="users-layout">
                <section className="panel">
                  <div className="panel-heading">
                    <h2>Tài khoản người dùng ({people.length})</h2>
                  </div>
                  {people.map((p) => (
                    <div className="user-row" key={p.id}>
                      <div>
                        <strong>{p.display_name}</strong>
                        <small>
                          {p.username} ·{" "}
                          {departments.find((d) => d.id === p.department_id)
                            ?.name || "Toàn cơ quan"}
                        </small>
                      </div>
                      <Badge>{roleNames[p.role]}</Badge>
                    </div>
                  ))}
                </section>
                <form className="panel form-panel" onSubmit={createUser}>
                  <h2>Cấp tài khoản</h2>
                  <label>
                    Họ tên
                    <input name="display_name" required />
                  </label>
                  <label>
                    Tên đăng nhập
                    <input
                      name="username"
                      required
                      minLength="3"
                      pattern="[a-zA-Z0-9_.-]+"
                    />
                  </label>
                  <label>
                    Mật khẩu ban đầu
                    <input
                      name="password"
                      required
                      type="password"
                      minLength="12"
                      maxLength="128"
                      autoComplete="new-password"
                    />
                  </label>
                  <label>
                    Vai trò
                    <select name="role">
                      <option value="staff">Chuyên viên</option>
                      <option value="manager">Trưởng phòng</option>
                      <option value="department_clerk">Văn thư phòng</option>
                      <option value="clerk">Văn thư cơ quan</option>
                      <option value="admin">Quản trị</option>
                    </select>
                  </label>
                  <label>
                    Đơn vị công tác
                    <select name="department_id">
                      <option value="">
                        Chọn đơn vị cho văn thư phòng, trưởng phòng hoặc chuyên viên
                      </option>
                      {departments.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button className="primary">Cấp tài khoản</button>
                </form>
              </div>
            )}
          </section>
        )}
      </div>
      {intake && (
        <Intake
          onClose={() => setIntake(false)}
          onSuccess={async (result) => {
            await loadDoc(result.id);
            const error = result.parse_error || result.analysis_error || result.analysis?.routing_error;
            if (error) notify(error, true);
            else if (result.analysis_job) notify("Đã tiếp nhận văn bản. Hệ thống đang nhận diện nhiệm vụ ở nền.");
            else if (result.analysis) notify(`Đã nhận diện ${result.analysis.created_tasks} công việc, ${result.analysis.routed_suggestions} công việc có phòng gợi ý.`);
            else notify("Đã tiếp nhận văn bản.");
          }}
          run={run}
        />
      )}{" "}
      {toast && (
        <div
          className={"toast " + (toast.error ? "error-toast" : "")}
          role={toast.error ? "alert" : "status"}
        >
          {toast.message}
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
