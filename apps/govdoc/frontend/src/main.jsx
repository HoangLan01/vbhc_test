import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import "./operations.css";

const roleNames = {
  admin: "Quản trị",
  clerk: "Văn thư",
  manager: "Trưởng phòng",
  staff: "Chuyên viên",
};
const statuses = {
  draft: "Chờ giao đơn vị",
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
  task_assigned: "Phân công chuyên viên",
  task_start: "Bắt đầu xử lý",
  task_submit: "Báo cáo hoàn thành",
  task_approve: "Nghiệm thu",
  task_return: "Yêu cầu bổ sung",
  task_recall: "Thu hồi công việc",
  task_cancel: "Hủy công việc",
};
let csrf = "";
async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  const data = await response.json();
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
        : ["draft", "submitted", "returned"].includes(status)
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

function Modal({ title, onClose, children }) {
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
        className="modal"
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
  const [busy, setBusy] = useState(false);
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
        [...form].filter(([k]) => !["file", "ocr"].includes(k)),
      );
      const result = await api("/documents", "POST", {
        ...payload,
        filename: file.name,
        content_base64: content,
        ocr: form.has("ocr"),
      });
      await onSuccess(result.id);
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
        <button className="primary" disabled={busy}>
          {busy ? "Đang tiếp nhận tài liệu…" : "Tiếp nhận văn bản"}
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

function RoutingAdvice({ taskId, onSelect, run }) {
  const [result, setResult] = useState(null),
    [busy, setBusy] = useState(false);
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
        Tham khảo gợi ý đơn vị
      </button>
      {result && (
        <div className="routing-advice">
          <p className="muted small">
            {result.abstain
              ? "Chưa đủ căn cứ để đề xuất duy nhất một phòng."
              : "Có ứng viên phù hợp chức năng đã khai báo."}{" "}
            Quyết định chuyển phòng do bạn thực hiện.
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
  const [selected, setSelected] = useState(doc.tasks[0]?.id || ""),
    [modal, setModal] = useState(""),
    [tab, setTab] = useState("text"),
    [history, setHistory] = useState([]),
    [busy, setBusy] = useState(false),
    [note, setNote] = useState(""),
    [department, setDepartment] = useState(""),
    [suggestionId, setSuggestionId] = useState(""),
    [assignee, setAssignee] = useState("");
  const central = ["admin", "clerk"].includes(user.role),
    task = doc.tasks.find((t) => t.id === selected) || doc.tasks[0];
  useEffect(() => {
    setNote("");
    setDepartment("");
    setSuggestionId("");
    setAssignee("");
  }, [selected]);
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
  async function analyze() {
    setBusy(true);
    await run(async () => {
      const result = await api("/documents/" + doc.id + "/analyze", "POST", {});
      await load(doc.id);
      notify(
        "Đã tạo " +
          result.created_tasks +
          " công việc dự kiến. Kiểm tra trước khi chuyển đơn vị.",
      );
    });
    setBusy(false);
  }
  const canAssign =
    task?.status === "dispatched" && (central || user.role === "manager");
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
                <button
                  className="subtle"
                  disabled={busy || !!doc.analysis || !doc.blocks.length}
                  onClick={analyze}
                >
                  Đề xuất công việc
                </button>
                <button className="primary" onClick={() => setModal("new")}>
                  <Icon name="plus" size={16} />
                  Thêm công việc
                </button>
              </>
            )}
          </div>
          {doc.analysis && central && (
            <p className="muted small">
              {doc.analysis.method.startsWith("phobert") &&
                "PhoBERT hỗ trợ nhận diện nhiệm vụ thuộc cấp xã; trường thông tin vẫn lấy bằng luật có nguồn. "}
              Danh sách đề xuất tự động cần được kiểm tra trước khi giao. Bạn có
              thể bổ sung hoặc hủy công việc.
            </p>
          )}
          <div className="task-list">
            {doc.tasks.map((t) => (
              <button
                key={t.id}
                onClick={() => setSelected(t.id)}
                className={
                  "task-card task-card-button " +
                  (task?.id === t.id ? "active" : "")
                }
              >
                <div>
                  <strong>{t.title}</strong>
                  <div className="card-meta">
                    <Badge status={t.status} />
                    {t.due_date && <span>Hạn: {t.due_date}</span>}
                  </div>
                </div>
              </button>
            ))}
            {!doc.tasks.length && (
              <div className="panel empty">
                <Icon name="check" size={38} />
                <h3>Chưa có công việc</h3>
                <p>
                  {central
                    ? "Tạo công việc cần triển khai từ nội dung văn bản."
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
              {task.status !== "cancelled" && task.status !== "completed" && (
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
                {central && task.status === "draft" && (
                  <button
                    className="primary"
                    disabled={busy || !department || !note.trim()}
                    onClick={() =>
                      change("/tasks/" + task.id + "/dispatch", {
                        version: task.version,
                        department_id: department,
                        suggestion_id: suggestionId,
                        note,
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
      {modal && (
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
  async function loadDoc(id) {
    const result = await api("/documents/" + id);
    setDoc(result);
    setPage("detail");
    await refresh();
  }
  function navigate(p) {
    setPage(p);
    setSearch("");
    setFilter("");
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
            key={doc.id}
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
                  ].map(([label, count, icon]) => (
                    <div className="stat" key={label}>
                      <span>
                        <Icon name={icon} />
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
                    <h2>Công việc cần được điều phối</h2>
                    <p>
                      {dashboard.pending || 0} công việc đang chờ giao đơn vị,
                      phân công hoặc bắt đầu xử lý.
                    </p>
                  </div>
                  <button className="subtle" onClick={() => navigate("tasks")}>
                    Xem công việc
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
                              onClick={() => run(() => loadDoc(t.document_id))}
                            >
                              Xử lý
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
                      <option value="clerk">Văn thư</option>
                      <option value="admin">Quản trị</option>
                    </select>
                  </label>
                  <label>
                    Đơn vị công tác
                    <select name="department_id">
                      <option value="">
                        Chọn đơn vị (bắt buộc với phòng/chuyên viên)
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
          onSuccess={loadDoc}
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
