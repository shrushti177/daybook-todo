(() => {
  "use strict";

  const state = {
    view: "all", // all | today | upcoming | high | completed | category
    category: null,
    status: "all", // all | active | completed
    sort: "position",
    q: "",
    tasks: [],
    stats: null,
    expandedSubtasks: new Set(),
    editingTaskId: null,
    draggedTaskId: null,
  };

  // DOM references
  const el = {
    sidebar: document.getElementById("sidebar"),
    sidebarBackdrop: document.getElementById("sidebar-backdrop"),
    mobileMenuBtn: document.getElementById("mobile-menu-btn"),
    themeToggle: document.getElementById("theme-toggle"),
    workspaceNameBtn: document.getElementById("workspace-name-btn"),
    workspaceName: document.getElementById("workspace-name"),
    liveDateChip: document.getElementById("live-date-chip"),
    heroGreeting: document.getElementById("hero-greeting"),
    heroPillActive: document.getElementById("hero-pill-active"),
    heroPillToday: document.getElementById("hero-pill-today"),
    progressRingFg: document.getElementById("progress-ring-fg"),
    progressPercent: document.getElementById("progress-percent"),
    progressCaption: document.getElementById("progress-caption"),
    overduePill: document.getElementById("overdue-pill"),
    countAll: document.getElementById("count-all"),
    countToday: document.getElementById("count-today"),
    countUpcoming: document.getElementById("count-upcoming"),
    countHigh: document.getElementById("count-high"),
    countCompleted: document.getElementById("count-completed"),
    categoryNavList: document.getElementById("category-nav-list"),
    viewTitle: document.getElementById("view-title"),
    viewSubtitle: document.getElementById("view-subtitle"),
    searchInput: document.getElementById("search-input"),
    clearCompletedBtn: document.getElementById("clear-completed-btn"),
    quickAddForm: document.getElementById("quick-add-form"),
    newTaskTitle: document.getElementById("new-task-title"),
    toggleDetailsBtn: document.getElementById("toggle-details-btn"),
    composerDetails: document.getElementById("composer-details"),
    newTaskPriority: document.getElementById("new-task-priority"),
    newTaskCategory: document.getElementById("new-task-category"),
    newTaskDue: document.getElementById("new-task-due"),
    newTaskNotes: document.getElementById("new-task-notes"),
    statusPills: document.getElementById("status-pills"),
    sortSelect: document.getElementById("sort-select"),
    taskList: document.getElementById("task-list"),
    emptyState: document.getElementById("empty-state"),
    emptyTitle: document.getElementById("empty-title"),
    emptyDesc: document.getElementById("empty-desc"),
    seedSamplesBtn: document.getElementById("seed-samples-btn"),
    editModal: document.getElementById("edit-modal"),
    closeModalBtn: document.getElementById("close-modal-btn"),
    cancelModalBtn: document.getElementById("cancel-modal-btn"),
    editTaskForm: document.getElementById("edit-task-form"),
    editTaskId: document.getElementById("edit-task-id"),
    editTaskTitle: document.getElementById("edit-task-title"),
    editTaskPriority: document.getElementById("edit-task-priority"),
    editTaskCategory: document.getElementById("edit-task-category"),
    editTaskDue: document.getElementById("edit-task-due"),
    clearEditDueBtn: document.getElementById("clear-edit-due-btn"),
    editTaskNotes: document.getElementById("edit-task-notes"),
    modalSubtaskList: document.getElementById("modal-subtask-list"),
    newSubtaskInput: document.getElementById("new-subtask-input"),
    addSubtaskBtn: document.getElementById("add-subtask-btn"),
    modalDeleteBtn: document.getElementById("modal-delete-btn"),
    toastContainer: document.getElementById("toast-container"),
  };

  // Utilities
  function isoDateOffset(days = 0) {
    const d = new Date();
    d.setDate(d.getDate() + days);
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    return `${yyyy}-${mm}-${dd}`;
  }

  function formatDueDate(isoDate) {
    if (!isoDate) return null;
    const today = isoDateOffset(0);
    const tomorrow = isoDateOffset(1);
    if (isoDate < today) {
      return { label: `Overdue · ${shortDate(isoDate)}`, tone: "overdue" };
    }
    if (isoDate === today) {
      return { label: "Today", tone: "today" };
    }
    if (isoDate === tomorrow) {
      return { label: "Tomorrow", tone: "normal" };
    }
    return { label: shortDate(isoDate), tone: "normal" };
  }

  function shortDate(isoDate) {
    const [y, m, d] = isoDate.split("-").map(Number);
    const dt = new Date(y, m - 1, d);
    return dt.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }

  async function api(url, options = {}) {
    const init = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const res = await fetch(url, init);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function showToast(message, actionLabel = null, onAction = null) {
    const toast = document.createElement("div");
    toast.className = "toast";

    const msgSpan = document.createElement("span");
    msgSpan.textContent = message;
    toast.appendChild(msgSpan);

    let dismissed = false;
    const removeToast = () => {
      if (dismissed) return;
      dismissed = true;
      toast.remove();
    };

    if (actionLabel && onAction) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "toast-action";
      btn.textContent = actionLabel;
      btn.addEventListener("click", () => {
        removeToast();
        onAction();
      });
      toast.appendChild(btn);
    }

    el.toastContainer.appendChild(toast);
    setTimeout(removeToast, actionLabel ? 5500 : 2800);
  }

  // Theme & Personalization
  function initTheme() {
    const saved = localStorage.getItem("taskflow-theme");
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = saved || (prefersDark ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);

    const savedAccent = localStorage.getItem("daybook-accent") || "iris";
    setAccent(savedAccent);

    const savedName = localStorage.getItem("daybook-workspace-name");
    if (savedName && el.workspaceName) {
      el.workspaceName.textContent = savedName;
    }

    updateClockGreeting();
  }

  function setAccent(accent) {
    document.documentElement.setAttribute("data-accent", accent);
    localStorage.setItem("daybook-accent", accent);
    document.querySelectorAll("[data-accent-pick]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.accentPick === accent);
    });
  }

  function renameWorkspace() {
    const current = el.workspaceName.textContent.trim() || "My Daybook";
    const next = window.prompt("Name your To-Do workspace:", current);
    if (next === null) return;
    const cleaned = next.trim().slice(0, 28);
    if (!cleaned) return;
    el.workspaceName.textContent = cleaned;
    localStorage.setItem("daybook-workspace-name", cleaned);
    showToast(`Renamed to "${cleaned}"`);
  }

  function updateClockGreeting() {
    const now = new Date();
    const hour = now.getHours();
    let greeting = "Good evening";
    if (hour < 12) greeting = "Good morning";
    else if (hour < 17) greeting = "Good afternoon";

    if (el.heroGreeting) {
      el.heroGreeting.textContent = `${greeting} — stay focused on what matters.`;
    }
    if (el.liveDateChip) {
      el.liveDateChip.textContent = now.toLocaleDateString(undefined, {
        weekday: "long",
        month: "short",
        day: "numeric",
      });
    }
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme") || "light";
    const next = current === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("taskflow-theme", next);
  }

  // Mobile sidebar
  function openMobileSidebar() {
    el.sidebar.classList.add("open");
    el.sidebarBackdrop.classList.remove("hidden");
  }

  function closeMobileSidebar() {
    el.sidebar.classList.remove("open");
    el.sidebarBackdrop.classList.add("hidden");
  }

  // Data Loading
  async function loadTasks() {
    const params = new URLSearchParams();
    if (state.q.trim()) params.set("q", state.q.trim());
    if (state.sort) params.set("sort", state.sort);

    // Server-side filters for category / completed view / status pills
    if (state.view === "completed") {
      params.set("status", "completed");
    } else if (state.view === "high") {
      params.set("status", "active");
      params.set("priority", "high");
    } else if (state.view === "category" && state.category) {
      params.set("category", state.category);
      if (state.status !== "all") params.set("status", state.status);
    } else if (state.status !== "all") {
      params.set("status", state.status);
    }

    try {
      const data = await api(`/api/tasks?${params.toString()}`);
      state.stats = data.stats;
      state.tasks = filterForSmartView(data.tasks);
      render();
    } catch (err) {
      showToast(err.message);
    }
  }

  function filterForSmartView(tasks) {
    const today = isoDateOffset(0);
    if (state.view === "today") {
      return tasks.filter(
        (t) => !t.completed && t.due_date !== null && t.due_date <= today
      );
    }
    if (state.view === "upcoming") {
      return tasks.filter(
        (t) => !t.completed && t.due_date !== null && t.due_date > today
      );
    }
    return tasks;
  }

  // Rendering
  function render() {
    renderSidebar();
    renderHeader();
    renderTaskList();
  }

  function renderSidebar() {
    const stats = state.stats || {
      total: 0,
      completed: 0,
      active: 0,
      overdue: 0,
      due_today: 0,
      upcoming: 0,
      high_priority: 0,
      completion_rate: 0,
      categories: {},
    };

    const pct = stats.completion_rate;
    const circumference = 2 * Math.PI * 22;
    el.progressRingFg.style.strokeDashoffset = String(
      circumference * (1 - pct / 100)
    );
    el.progressPercent.textContent = `${pct}%`;
    el.progressCaption.textContent = `${stats.completed} of ${stats.total} completed`;

    if (stats.overdue > 0) {
      el.overduePill.textContent = `${stats.overdue} overdue`;
      el.overduePill.classList.remove("hidden");
    } else {
      el.overduePill.classList.add("hidden");
    }

    el.countAll.textContent = String(stats.active);
    el.countToday.textContent = String(stats.due_today + stats.overdue);
    el.countUpcoming.textContent = String(stats.upcoming);
    el.countHigh.textContent = String(stats.high_priority);
    el.countCompleted.textContent = String(stats.completed);

    // Nav active states
    document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === state.view);
    });

    // Categories
    el.categoryNavList.textContent = "";
    const categoryEntries = Object.entries(stats.categories || {}).sort((a, b) =>
      a[0].localeCompare(b[0])
    );

    if (categoryEntries.length === 0) {
      const hint = document.createElement("div");
      hint.className = "nav-label";
      hint.style.textTransform = "none";
      hint.style.letterSpacing = "0";
      hint.style.fontWeight = "400";
      hint.textContent = "No categories yet";
      el.categoryNavList.appendChild(hint);
    } else {
      for (const [catName, counts] of categoryEntries) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className =
          "nav-item" +
          (state.view === "category" && state.category === catName ? " active" : "");

        const dot = document.createElement("span");
        dot.className = "category-dot";

        const label = document.createElement("span");
        label.className = "nav-text";
        label.textContent = catName;

        const badge = document.createElement("span");
        badge.className = "nav-badge";
        badge.textContent = String(counts.active);

        btn.append(dot, label, badge);
        btn.addEventListener("click", () => {
          state.view = "category";
          state.category = catName;
          closeMobileSidebar();
          loadTasks();
        });
        el.categoryNavList.appendChild(btn);
      }
    }
  }

  function renderHeader() {
    const titles = {
      all: ["All Tasks", "Everything on your plate, organized in one place."],
      today: ["Today", "Tasks due today and overdue items needing attention."],
      upcoming: ["Upcoming", "Scheduled tasks coming up after today."],
      high: ["High Priority", "Your most impactful active tasks."],
      completed: ["Completed", "Finished tasks you can review or clear."],
      category: [state.category || "Category", `Tasks tagged under ${state.category || "Category"}.`],
    };

    const [title, subtitle] = titles[state.view] || titles.all;
    el.viewTitle.textContent = title;
    el.viewSubtitle.textContent = subtitle;

    const showStatusPills = state.view === "all" || state.view === "category";
    el.statusPills.classList.toggle("hidden", !showStatusPills);

    el.statusPills.querySelectorAll(".pill").forEach((pill) => {
      pill.classList.toggle("active", pill.dataset.status === state.status);
    });

    const hasCompleted = (state.stats?.completed || 0) > 0;
    el.clearCompletedBtn.classList.toggle("hidden", !hasCompleted);

    if (el.heroPillActive && el.heroPillToday && state.stats) {
      const active = state.stats.active || 0;
      const dueNow = (state.stats.due_today || 0) + (state.stats.overdue || 0);
      el.heroPillActive.textContent = `${active} active`;
      el.heroPillToday.textContent = `${dueNow} due today`;
    }
  }

  function renderTaskList() {
    el.taskList.textContent = "";

    if (state.tasks.length === 0) {
      el.emptyState.classList.remove("hidden");
      const totalInDb = state.stats?.total || 0;
      if (state.q.trim()) {
        el.emptyTitle.textContent = "No matching tasks";
        el.emptyDesc.textContent = `Nothing matched "${state.q.trim()}". Try clearing your search.`;
        el.seedSamplesBtn.classList.add("hidden");
      } else if (totalInDb === 0) {
        el.emptyTitle.textContent = "Your list is clear";
        el.emptyDesc.textContent = "Add a task above, or load a few examples to explore features.";
        el.seedSamplesBtn.classList.remove("hidden");
      } else {
        el.emptyTitle.textContent = "Nothing here right now";
        el.emptyDesc.textContent = "No tasks match the current view or filter.";
        el.seedSamplesBtn.classList.add("hidden");
      }
      return;
    }

    el.emptyState.classList.add("hidden");
    const allowDrag = state.sort === "position";

    for (const task of state.tasks) {
      el.taskList.appendChild(createTaskCard(task, allowDrag));
    }
  }

  function createTaskCard(task, allowDrag) {
    const li = document.createElement("li");
    li.className = "task-card" + (task.completed ? " completed" : "");
    li.dataset.id = String(task.id);
    li.dataset.priority = task.priority;
    if (allowDrag) {
      li.draggable = true;
      attachDragEvents(li, task.id);
    }

    const main = document.createElement("div");
    main.className = "task-main";

    // Drag handle
    const handle = document.createElement("span");
    handle.className = "drag-handle" + (allowDrag ? "" : " disabled");
    handle.title = "Drag to reorder";
    handle.setAttribute("aria-hidden", "true");
    handle.textContent = "⋮⋮";

    // Checkbox
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.className = "task-checkbox";
    checkbox.checked = task.completed;
    checkbox.setAttribute("aria-label", `Mark "${task.title}" as ${task.completed ? "active" : "completed"}`);
    checkbox.addEventListener("change", () => toggleTaskCompleted(task));

    // Body
    const body = document.createElement("div");
    body.className = "task-body";

    const titleRow = document.createElement("div");
    titleRow.className = "task-title-row";
    const titleSpan = document.createElement("span");
    titleSpan.className = "task-title";
    titleSpan.textContent = task.title;
    titleRow.appendChild(titleSpan);
    body.appendChild(titleRow);

    if (task.notes) {
      const notesP = document.createElement("p");
      notesP.className = "task-notes";
      notesP.textContent = task.notes;
      body.appendChild(notesP);
    }

    // Meta badges
    const meta = document.createElement("div");
    meta.className = "task-meta";

    const priorityBadge = document.createElement("span");
    priorityBadge.className = `badge badge-priority-${task.priority}`;
    priorityBadge.textContent =
      task.priority.charAt(0).toUpperCase() + task.priority.slice(1);
    meta.appendChild(priorityBadge);

    const catBadge = document.createElement("span");
    catBadge.className = "badge badge-category";
    catBadge.textContent = task.category;
    meta.appendChild(catBadge);

    if (task.due_date) {
      const dueInfo = formatDueDate(task.due_date);
      const dueBadge = document.createElement("span");
      dueBadge.className =
        "badge badge-due" +
        (!task.completed && dueInfo.tone !== "normal" ? ` ${dueInfo.tone}` : "");
      dueBadge.textContent = task.completed ? shortDate(task.due_date) : dueInfo.label;
      meta.appendChild(dueBadge);
    }

    if (task.subtasks && task.subtasks.length > 0) {
      const doneCount = task.subtasks.filter((s) => s.completed).length;
      const subBtn = document.createElement("button");
      subBtn.type = "button";
      subBtn.className = "subtask-toggle-btn";
      subBtn.textContent = `Checklist ${doneCount}/${task.subtasks.length}`;
      subBtn.addEventListener("click", () => {
        if (state.expandedSubtasks.has(task.id)) {
          state.expandedSubtasks.delete(task.id);
        } else {
          state.expandedSubtasks.add(task.id);
        }
        renderTaskList();
      });
      meta.appendChild(subBtn);
    }

    body.appendChild(meta);

    // Actions
    const actions = document.createElement("div");
    actions.className = "task-actions";

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "icon-btn";
    editBtn.title = "Edit task";
    editBtn.setAttribute("aria-label", "Edit task");
    editBtn.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z"/></svg>';
    editBtn.addEventListener("click", () => openEditModal(task.id));

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "icon-btn";
    deleteBtn.title = "Delete task";
    deleteBtn.setAttribute("aria-label", "Delete task");
    deleteBtn.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>';
    deleteBtn.addEventListener("click", () => deleteTask(task));

    actions.append(editBtn, deleteBtn);
    main.append(handle, checkbox, body, actions);
    li.appendChild(main);

    // Expanded inline subtasks
    if (task.subtasks && task.subtasks.length > 0 && state.expandedSubtasks.has(task.id)) {
      const subList = document.createElement("div");
      subList.className = "inline-subtasks";
      for (const sub of task.subtasks) {
        const row = document.createElement("label");
        row.className = "inline-subtask-item" + (sub.completed ? " done" : "");

        const subCheck = document.createElement("input");
        subCheck.type = "checkbox";
        subCheck.checked = sub.completed;
        subCheck.addEventListener("change", () => toggleSubtask(sub.id, !sub.completed));

        const subText = document.createElement("span");
        subText.textContent = sub.title;

        row.append(subCheck, subText);
        subList.appendChild(row);
      }
      li.appendChild(subList);
    }

    return li;
  }

  // Drag-and-Drop Reordering
  function attachDragEvents(li, taskId) {
    li.addEventListener("dragstart", (e) => {
      state.draggedTaskId = taskId;
      li.classList.add("dragging");
      if (e.dataTransfer) {
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(taskId));
      }
    });

    li.addEventListener("dragend", () => {
      state.draggedTaskId = null;
      document
        .querySelectorAll(".task-card")
        .forEach((node) => node.classList.remove("dragging", "drag-over"));
    });

    li.addEventListener("dragover", (e) => {
      e.preventDefault();
      if (state.draggedTaskId === null || state.draggedTaskId === taskId) return;
      li.classList.add("drag-over");
    });

    li.addEventListener("dragleave", () => {
      li.classList.remove("drag-over");
    });

    li.addEventListener("drop", async (e) => {
      e.preventDefault();
      li.classList.remove("drag-over");
      const draggedId = state.draggedTaskId;
      if (draggedId === null || draggedId === taskId) return;

      const ids = state.tasks.map((t) => t.id);
      const fromIdx = ids.indexOf(draggedId);
      const toIdx = ids.indexOf(taskId);
      if (fromIdx === -1 || toIdx === -1) return;

      ids.splice(fromIdx, 1);
      ids.splice(toIdx, 0, draggedId);

      // Optimistic local reorder
      const mapById = new Map(state.tasks.map((t) => [t.id, t]));
      state.tasks = ids.map((id) => mapById.get(id));
      renderTaskList();

      try {
        await api("/api/tasks/reorder", {
          method: "POST",
          body: JSON.stringify({ ordered_ids: ids }),
        });
      } catch (err) {
        showToast(err.message);
        loadTasks();
      }
    });
  }

  // Mutations
  async function handleQuickAdd(e) {
    e.preventDefault();
    const title = el.newTaskTitle.value.trim();
    if (!title) return;

    const payload = {
      title,
      priority: el.newTaskPriority.value,
      category: el.newTaskCategory.value.trim() || (state.view === "category" ? state.category : "Personal"),
      due_date: el.newTaskDue.value || (state.view === "today" ? isoDateOffset(0) : null),
      notes: el.newTaskNotes.value.trim(),
    };

    try {
      await api("/api/tasks", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      el.newTaskTitle.value = "";
      el.newTaskNotes.value = "";
      el.newTaskDue.value = "";
      el.newTaskPriority.value = "medium";
      showToast("Task added");
      await loadTasks();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function toggleTaskCompleted(task) {
    try {
      await api(`/api/tasks/${task.id}`, {
        method: "PATCH",
        body: JSON.stringify({ completed: !task.completed }),
      });
      await loadTasks();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function deleteTask(task) {
    const snapshot = {
      title: task.title,
      notes: task.notes,
      priority: task.priority,
      category: task.category,
      due_date: task.due_date,
      completed: task.completed,
      subtasks: (task.subtasks || []).map((s) => ({
        title: s.title,
        completed: s.completed,
      })),
    };

    try {
      await api(`/api/tasks/${task.id}`, { method: "DELETE" });
      if (state.editingTaskId === task.id) {
        closeEditModal();
      }
      await loadTasks();
      showToast("Task deleted", "Undo", async () => {
        try {
          await api("/api/tasks", {
            method: "POST",
            body: JSON.stringify(snapshot),
          });
          await loadTasks();
        } catch (err) {
          showToast(err.message);
        }
      });
    } catch (err) {
      showToast(err.message);
    }
  }

  async function clearCompleted() {
    try {
      const res = await api("/api/tasks/clear-completed", { method: "POST" });
      showToast(`Cleared ${res.deleted} completed task${res.deleted === 1 ? "" : "s"}`);
      await loadTasks();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function toggleSubtask(subtaskId, completed) {
    try {
      await api(`/api/subtasks/${subtaskId}`, {
        method: "PATCH",
        body: JSON.stringify({ completed }),
      });
      await loadTasks();
      if (state.editingTaskId !== null) {
        renderModalSubtasks();
      }
    } catch (err) {
      showToast(err.message);
    }
  }

  async function loadSampleTasks() {
    const samples = [
      {
        title: "Finalize weekly priorities & sprint roadmap",
        notes: "Focus on the top 3 deliverables before checking email.",
        priority: "high",
        category: "Work",
        due_date: isoDateOffset(0),
        subtasks: [
          { title: "Review open pull requests", completed: true },
          { title: "Outline milestones for Friday demo", completed: false },
        ],
      },
      {
        title: "Evening 30-minute run & stretch",
        notes: "Aim for a steady pace around the park loop.",
        priority: "medium",
        category: "Health",
        due_date: isoDateOffset(0),
      },
      {
        title: "Pick up fresh coffee beans and groceries",
        notes: "Oat milk, avocados, sourdough, espresso roast.",
        priority: "low",
        category: "Shopping",
        due_date: isoDateOffset(1),
      },
      {
        title: "Read Chapter 4 of Designing Data-Intensive Apps",
        notes: "Take summary notes on encoding and schema evolution.",
        priority: "medium",
        category: "Study",
        due_date: isoDateOffset(3),
      },
    ];

    try {
      for (const item of samples) {
        await api("/api/tasks", {
          method: "POST",
          body: JSON.stringify(item),
        });
      }
      showToast("Sample tasks loaded");
      await loadTasks();
    } catch (err) {
      showToast(err.message);
    }
  }

  // Edit Modal
  function openEditModal(taskId) {
    const task = state.tasks.find((t) => t.id === taskId);
    if (!task) return;
    state.editingTaskId = taskId;
    el.editTaskId.value = String(task.id);
    el.editTaskTitle.value = task.title;
    el.editTaskPriority.value = task.priority;
    el.editTaskCategory.value = task.category;
    el.editTaskDue.value = task.due_date || "";
    el.editTaskNotes.value = task.notes || "";
    el.newSubtaskInput.value = "";
    renderModalSubtasks();
    el.editModal.classList.remove("hidden");
    el.editTaskTitle.focus();
  }

  function closeEditModal() {
    state.editingTaskId = null;
    el.editModal.classList.add("hidden");
  }

  function renderModalSubtasks() {
    el.modalSubtaskList.textContent = "";
    const task = state.tasks.find((t) => t.id === state.editingTaskId);
    if (!task) return;

    for (const sub of task.subtasks || []) {
      const li = document.createElement("li");
      li.className = "modal-subtask-row" + (sub.completed ? " done" : "");

      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = sub.completed;
      cb.addEventListener("change", () => toggleSubtask(sub.id, !sub.completed));

      const title = document.createElement("span");
      title.textContent = sub.title;

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "icon-btn";
      delBtn.title = "Remove subtask";
      delBtn.textContent = "×";
      delBtn.addEventListener("click", async () => {
        try {
          await api(`/api/subtasks/${sub.id}`, { method: "DELETE" });
          await loadTasks();
          renderModalSubtasks();
        } catch (err) {
          showToast(err.message);
        }
      });

      li.append(cb, title, delBtn);
      el.modalSubtaskList.appendChild(li);
    }
  }

  async function addSubtaskFromModal() {
    const taskId = state.editingTaskId;
    const title = el.newSubtaskInput.value.trim();
    if (!taskId || !title) return;

    try {
      await api(`/api/tasks/${taskId}/subtasks`, {
        method: "POST",
        body: JSON.stringify({ title }),
      });
      el.newSubtaskInput.value = "";
      await loadTasks();
      renderModalSubtasks();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function saveEditModal(e) {
    e.preventDefault();
    const taskId = state.editingTaskId;
    if (!taskId) return;

    const payload = {
      title: el.editTaskTitle.value.trim(),
      priority: el.editTaskPriority.value,
      category: el.editTaskCategory.value.trim() || "Personal",
      due_date: el.editTaskDue.value || null,
      notes: el.editTaskNotes.value.trim(),
    };

    try {
      await api(`/api/tasks/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      closeEditModal();
      showToast("Changes saved");
      await loadTasks();
    } catch (err) {
      showToast(err.message);
    }
  }

  // Event Binding
  function bindEvents() {
    el.themeToggle.addEventListener("click", toggleTheme);
    el.workspaceNameBtn?.addEventListener("click", renameWorkspace);
    document.querySelectorAll("[data-accent-pick]").forEach((btn) => {
      btn.addEventListener("click", () => setAccent(btn.dataset.accentPick));
    });
    el.mobileMenuBtn.addEventListener("click", openMobileSidebar);
    el.sidebarBackdrop.addEventListener("click", closeMobileSidebar);

    document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.view = btn.dataset.view;
        state.category = null;
        closeMobileSidebar();
        loadTasks();
      });
    });

    el.statusPills.querySelectorAll(".pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        state.status = pill.dataset.status;
        loadTasks();
      });
    });

    el.sortSelect.addEventListener("change", () => {
      state.sort = el.sortSelect.value;
      loadTasks();
    });

    let searchTimer = null;
    el.searchInput.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.q = el.searchInput.value;
        loadTasks();
      }, 150);
    });

    el.clearCompletedBtn.addEventListener("click", clearCompleted);
    el.quickAddForm.addEventListener("submit", handleQuickAdd);

    el.toggleDetailsBtn.addEventListener("click", () => {
      const hidden = el.composerDetails.classList.toggle("hidden");
      el.toggleDetailsBtn.setAttribute("aria-expanded", String(!hidden));
    });

    document.querySelectorAll("[data-quick-date]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const offset = btn.dataset.quickDate === "tomorrow" ? 1 : 0;
        el.newTaskDue.value = isoDateOffset(offset);
      });
    });

    el.seedSamplesBtn.addEventListener("click", loadSampleTasks);

    // Modal events
    el.closeModalBtn.addEventListener("click", closeEditModal);
    el.cancelModalBtn.addEventListener("click", closeEditModal);
    el.editModal.addEventListener("click", (e) => {
      if (e.target === el.editModal) closeEditModal();
    });
    el.clearEditDueBtn.addEventListener("click", () => {
      el.editTaskDue.value = "";
    });
    el.addSubtaskBtn.addEventListener("click", addSubtaskFromModal);
    el.newSubtaskInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        addSubtaskFromModal();
      }
    });
    el.editTaskForm.addEventListener("submit", saveEditModal);
    el.modalDeleteBtn.addEventListener("click", () => {
      const task = state.tasks.find((t) => t.id === state.editingTaskId);
      if (task) deleteTask(task);
    });

    // Global keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      const tag = document.activeElement?.tagName;
      const inInput = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";

      if (e.key === "Escape") {
        if (!el.editModal.classList.contains("hidden")) {
          closeEditModal();
        } else if (document.activeElement === el.searchInput && el.searchInput.value) {
          el.searchInput.value = "";
          state.q = "";
          loadTasks();
        }
        return;
      }

      if (inInput) return;

      if (e.key === "/" || (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey))) {
        e.preventDefault();
        el.searchInput.focus();
      } else if (e.key.toLowerCase() === "n") {
        e.preventDefault();
        el.newTaskTitle.focus();
      }
    });
  }

  // Bootstrap
  initTheme();
  bindEvents();
  loadTasks();
})();
