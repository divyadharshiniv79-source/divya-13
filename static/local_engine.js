/* PRIORITY AI – Client-Side Static Deployment Engine (for GitHub Pages / static hosts)
 * Used automatically ONLY when no Python /api/* backend is reachable.
 * Localhost always uses the Python + SQLite backend.
 */

(function () {
  const STORAGE_KEY = "priority_ai_static_db_v1";

  const IMPORTANCE_WEIGHTS = { Critical: 1.0, High: 0.78, Medium: 0.52, Low: 0.28 };
  const WORKFLOW_STAGES = [
    [1, "Research & Gathering", ["research", "literature", "read", "reading", "notes", "gather", "survey", "syllabus"]],
    [2, "Planning & Design", ["outline", "design", "architecture", "plan", "proposal", "setup", "wire", "schema"]],
    [3, "Execution & Drafting", ["draft", "write", "implement", "code", "build", "solve", "calibrate", "experiment", "prepare"]],
    [4, "Review & Testing", ["test", "debug", "review", "edit", "proofread", "verify", "benchmark"]],
    [5, "Delivery & Presentation", ["slides", "presentation", "rehearse", "practice", "submit", "upload", "demo", "defense"]],
  ];
  const STOP_WORDS = new Set(["the", "and", "for", "with", "into", "from", "that", "this", "your", "about", "task", "tasks", "complete", "finish", "work", "study", "prepare", "make"]);

  function nowIso() {
    return new Date().toISOString().slice(0, 19);
  }

  function isoOffset(days = 0, hours = 0) {
    const d = new Date(Date.now() + (days * 24 + hours) * 3600000);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }

  function loadDB() {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      try {
        return JSON.parse(raw);
      } catch (_) {}
    }
    const fresh = {
      nextTaskId: 1,
      nextDelayId: 1,
      nextBlockId: 1,
      nextProdId: 1,
      nextChatId: 1,
      profile: {
        id: 1,
        name: "Alex Rivera",
        major: "Computer Science",
        daily_study_hours: 5.0,
        preferred_start_hour: 9,
        llm_provider: "local",
        llm_api_key: "",
        llm_model: "",
        demo_mode: false,
        has_api_key: false,
      },
      tasks: [],
      delay_logs: [],
      schedule_blocks: [],
      productivity_logs: [],
      chat_messages: [],
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(fresh));
    return fresh;
  }

  function saveDB(db) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(db));
  }

  function parseDt(str) {
    if (!str) return new Date();
    const d = new Date(str);
    return Number.isNaN(d.getTime()) ? new Date() : d;
  }

  function remainingMins(t, predMins) {
    if (t.status === "completed") return 0;
    const est = predMins > 0 ? predMins : t.estimated_minutes || 60;
    const prog = Math.max(0, Math.min(100, Number(t.progress || 0)));
    return Math.max(10, Math.ceil(est * (1 - prog / 100)));
  }

  function titleTokens(t) {
    const text = `${t.title || ""} ${t.description || ""}`.toLowerCase();
    const words = text.match(/[a-z]{3,}/g) || [];
    return new Set(words.filter((w) => !STOP_WORDS.has(w)));
  }

  function workflowStage(t) {
    const text = `${t.title || ""} ${t.description || ""}`.toLowerCase();
    for (const [num, name, kws] of WORKFLOW_STAGES) {
      if (kws.some((k) => new RegExp(`\\b${k}\\b`).test(text))) return [num, name];
    }
    return null;
  }

  function analyzeReadiness(t, taskMap) {
    const missing = [];
    const blocked = [];
    if (!t.readiness_notes) missing.push("Study notes / instructions");
    if (!t.readiness_docs) missing.push("Required documents / files");
    if (!t.readiness_materials) missing.push("Tools / materials");
    (t.prerequisite_ids || []).forEach((pid) => {
      const pt = taskMap[pid];
      if (pt && pt.status !== "completed") {
        blocked.push({ id: pt.id, title: pt.title, progress: pt.progress || 0 });
      }
    });
    if (blocked.length) missing.push(`Prerequisite task(s): ${blocked.map((p) => p.title).join(", ")}`);
    let score = (t.readiness_notes ? 25 : 0) + (t.readiness_docs ? 25 : 0) + (t.readiness_materials ? 25 : 0) + (blocked.length === 0 ? 25 : 0);
    const status = blocked.length ? "Blocked" : score >= 95 ? "Ready" : score >= 50 ? "Partially Ready" : "Unprepared";
    return {
      score,
      status,
      has_notes: !!t.readiness_notes,
      has_docs: !!t.readiness_docs,
      has_materials: !!t.readiness_materials,
      blocked_prerequisites: blocked,
      missing_items: missing,
    };
  }

  function predictProductivity(tasks, logs) {
    if (!logs.length) {
      return {
        has_history: false,
        sample_count: 0,
        overall_multiplier: 1.0,
        accuracy_pct: null,
        category_stats: [],
        task_predictions: [],
        insight: "No completed task duration history yet. Complete tasks with actual time logged to unlock personalized time predictions.",
      };
    }
    const ratios = [];
    const byCat = {};
    logs.forEach((l) => {
      const est = Math.max(1, l.estimated_minutes || 60);
      const act = Math.max(1, l.actual_minutes || est);
      ratios.push(act / est);
      const c = l.category || "General";
      byCat[c] = byCat[c] || [];
      byCat[c].push([est, act]);
    });
    const overallMult = Number((ratios.reduce((a, b) => a + b, 0) / ratios.length).toFixed(2));
    const absErr = ratios.map((r) => Math.abs(1 - r));
    const acc = Number(Math.max(0, (1 - absErr.reduce((a, b) => a + b, 0) / absErr.length) * 100).toFixed(1));

    const catMults = {};
    const category_stats = Object.keys(byCat)
      .sort()
      .map((cat) => {
        const pairs = byCat[cat];
        const mult = Number((pairs.map(([e, a]) => a / e).reduce((x, y) => x + y, 0) / pairs.length).toFixed(2));
        catMults[cat] = mult;
        const avgEst = Math.round(pairs.reduce((x, [e]) => x + e, 0) / pairs.length);
        const avgAct = Math.round(pairs.reduce((x, [, a]) => x + a, 0) / pairs.length);
        const bias = mult > 1.05 ? `+${Math.round((mult - 1) * 100)}% longer than estimated` : mult < 0.95 ? `${Math.round((1 - mult) * 100)}% faster than estimated` : "On target";
        return { category: cat, completed_count: pairs.length, multiplier: mult, avg_estimated_minutes: avgEst, avg_actual_minutes: avgAct, bias_label: bias };
      });

    const task_predictions = tasks
      .filter((t) => t.status !== "completed")
      .map((t) => {
        const est = Number(t.estimated_minutes || 0);
        const cat = t.category || "General";
        const mult = catMults[cat] || overallMult;
        const pred = Math.max(15, Math.round(((est > 0 ? est : 60) * mult) / 5) * 5);
        return { task_id: t.id, title: t.title, category: cat, user_estimated_minutes: est, predicted_minutes: pred, multiplier_used: mult, used_category_history: cat in catMults };
      });

    return {
      has_history: true,
      sample_count: ratios.length,
      overall_multiplier: overallMult,
      accuracy_pct: acc,
      category_stats,
      task_predictions,
      insight: `Across ${ratios.length} completed tasks, you average ${overallMult}x your estimated time (accuracy ${acc}%).`,
    };
  }

  function detectDependencies(tasks) {
    const taskMap = Object.fromEntries(tasks.map((t) => [t.id, t]));
    const explicit_links = [];
    const downstream_counts = {};
    tasks.forEach((t) => {
      (t.prerequisite_ids || []).forEach((pid) => {
        if (taskMap[pid] && pid !== t.id) {
          downstream_counts[pid] = (downstream_counts[pid] || 0) + 1;
          explicit_links.push({
            from_id: pid,
            from_title: taskMap[pid].title,
            from_status: taskMap[pid].status,
            to_id: t.id,
            to_title: t.title,
            to_status: t.status,
            type: "explicit",
            reason: "Configured prerequisite link",
          });
        }
      });
    });

    const hidden_suggestions = [];
    const pending = tasks.filter((t) => t.status !== "completed");
    for (const a of pending) {
      const sa = workflowStage(a);
      const ta = titleTokens(a);
      const ca = (a.course || "").trim().toLowerCase();
      for (const b of pending) {
        if (a.id === b.id || (b.prerequisite_ids || []).includes(a.id)) continue;
        const sb = workflowStage(b);
        const tb = titleTokens(b);
        const shared = [...ta].filter((w) => tb.has(w));
        const sameCourse = Boolean(ca && ca === (b.course || "").trim().toLowerCase());
        if (sa && sb && sa[0] < sb[0] && (sameCourse || shared.length >= 1)) {
          let conf = 60 + (sameCourse ? 18 : 0) + Math.min(18, shared.length * 9);
          const warn = parseDt(a.deadline) > parseDt(b.deadline);
          if (!warn) conf += 4;
          hidden_suggestions.push({
            from_id: a.id,
            from_title: a.title,
            to_id: b.id,
            to_title: b.title,
            from_stage: sa[1],
            to_stage: sb[1],
            confidence: Math.min(96, conf),
            deadline_inversion_warning: warn,
            reason: `'${a.title}' (${sa[1]}) logically precedes '${b.title}' (${sb[1]})${sameCourse ? " in " + a.course : ""}`,
          });
        }
      }
    }
    hidden_suggestions.sort((x, y) => y.confidence - x.confidence);
    return { explicit_links, hidden_suggestions, downstream_counts };
  }

  function computeBuffer(t, mult) {
    const now = new Date();
    const dl = parseDt(t.deadline);
    const est = Math.max(15, Number(t.estimated_minutes || 60)) * Math.max(1, mult);
    const impHrs = { Critical: 18, High: 12, Medium: 8, Low: 4 }[t.importance || "Medium"] || 8;
    const totalBuf = Number((impHrs + Math.max(4, (est / 60) * 2.5) + Math.min(18, (t.postpone_count || 0) * 4)).toFixed(1));
    const hrsLeft = (dl - now) / 3600000;
    let targetDt = now;
    let status = "Overdue";
    if (hrsLeft > 0) {
      const eff = Math.min(totalBuf, Math.max(1, hrsLeft * 0.45));
      targetDt = new Date(dl.getTime() - eff * 3600000);
      const toTarget = (targetDt - now) / 3600000;
      status = toTarget <= 6 ? "Critical" : toTarget <= 24 ? "Tight" : "Healthy";
    }
    const localTarget = new Date(targetDt.getTime() - targetDt.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    return { official_deadline: t.deadline, recommended_target: localTarget, buffer_hours: totalBuf, buffer_status: status, hours_until_deadline: Number(hrsLeft.toFixed(1)) };
  }

  function evalConfidence(t, hasHist) {
    const missing = [];
    let score = 100;
    if (!t.estimated_minutes || Number(t.estimated_minutes) <= 0) { score -= 24; missing.push("Estimated completion time"); }
    if (!(t.description || "").trim()) { score -= 14; missing.push("Task description / scope"); }
    if (!(t.course || "").trim()) { score -= 10; missing.push("Course or subject tag"); }
    if (!t.readiness_notes && !t.readiness_docs && !t.readiness_materials) { score -= 16; missing.push("Readiness checklist"); }
    if (!hasHist) { score -= 10; missing.push("Personal historical completion data"); }
    score = Math.max(25, Math.min(98, score));
    return { confidence_pct: score, confidence_level: score >= 80 ? "High" : score >= 55 ? "Medium" : "Low", missing_info: missing };
  }

  function scoreAll(db) {
    const now = new Date();
    const taskMap = Object.fromEntries(db.tasks.map((t) => [t.id, t]));
    const prod = predictProductivity(db.tasks, db.productivity_logs);
    const predMap = Object.fromEntries(prod.task_predictions.map((p) => [p.task_id, p]));
    const deps = detectDependencies(db.tasks);

    return db.tasks
      .map((t) => {
        const readiness = analyzeReadiness(t, taskMap);
        const pred = predMap[t.id];
        const predMins = pred ? pred.predicted_minutes : Math.max(30, Number(t.estimated_minutes || 60));
        const mult = pred ? pred.multiplier_used : prod.overall_multiplier;
        const buffer = computeBuffer(t, mult);
        const confidence = evalConfidence(t, prod.has_history);
        const hrsLeft = (parseDt(t.deadline) - now) / 3600000;
        const isOverdue = t.status !== "completed" && hrsLeft < 0;
        const down = deps.downstream_counts[t.id] || 0;
        const remMins = remainingMins(t, predMins);

        let score = 0;
        const reasons = [];
        if (t.status === "completed") {
          reasons.push("Task is completed.");
        } else {
          const urg = hrsLeft <= 0 ? 40 : hrsLeft <= 12 ? 37 : hrsLeft <= 24 ? 33 : hrsLeft <= 48 ? 26 : hrsLeft <= 96 ? 18 : Math.max(5, 18 - (hrsLeft - 96) / 24);
          const imp = (IMPORTANCE_WEIGHTS[t.importance || "Medium"] || 0.52) * 26;
          const depS = Math.min(14, down * 8);
          const delS = Math.min(10, (t.postpone_count || 0) * 3.5);
          const effS = Math.min(10, (remMins / Math.max(1, Math.max(6, hrsLeft) * 60)) * 24);
          const rAdj = readiness.blocked_prerequisites.length ? -18 : readiness.score < 50 ? -6 : 0;
          score = Number(Math.max(5, Math.min(100, urg + imp + depS + delS + effS + rAdj)).toFixed(1));
          if (isOverdue) reasons.push(`Overdue by ${Math.abs(hrsLeft).toFixed(1)}h — immediate recovery needed`);
          else if (hrsLeft <= 24) reasons.push(`Due in ${Math.max(1, Math.round(hrsLeft))}h`);
          if (t.importance === "Critical" || t.importance === "High") reasons.push(`${t.importance} academic importance`);
          if (down > 0) reasons.push(`Unlocks ${down} dependent task(s)`);
          if ((t.postpone_count || 0) >= 2) reasons.push(`Postponed ${t.postpone_count} times`);
          if (readiness.blocked_prerequisites.length) reasons.push("Blocked by incomplete prerequisite");
        }

        return {
          ...t,
          priority_score: score,
          is_overdue: isOverdue,
          hours_until_deadline: Number(hrsLeft.toFixed(1)),
          predicted_minutes: predMins,
          remaining_minutes: remMins,
          readiness,
          buffer,
          confidence,
          downstream_dependents: down,
          priority_reasons: reasons,
        };
      })
      .sort((a, b) => (a.status === "completed") - (b.status === "completed") || b.priority_score - a.priority_score || a.hours_until_deadline - b.hours_until_deadline);
  }

  function generateSchedule(scored, capHrs, startHr, lockedBlocks = [], lostToday = 0) {
    const today = new Date();
    const dayCap = {};
    const dayNext = {};
    const blocks = [...lockedBlocks.map((b) => ({ ...b }))];
    for (let i = 0; i < 7; i++) {
      const d = new Date(today.getTime() + i * 86400000).toISOString().slice(0, 10);
      const hrs = Math.max(0, capHrs - (i === 0 ? lostToday : 0));
      dayCap[d] = Math.round(hrs * 60);
      dayNext[d] = i === 0 ? Math.min(22, Math.max(startHr, today.getHours() + 1)) : startHr;
    }
    const lockedByTask = {};
    lockedBlocks.forEach((lb) => {
      if (dayCap[lb.scheduled_date] !== undefined) {
        dayCap[lb.scheduled_date] = Math.max(0, dayCap[lb.scheduled_date] - lb.duration_minutes);
      }
      if (lb.task_id) lockedByTask[lb.task_id] = (lockedByTask[lb.task_id] || 0) + lb.duration_minutes;
    });

    const at_risk_tasks = [];
    const unscheduled_tasks = [];
    scored
      .filter((t) => t.status !== "completed")
      .forEach((t) => {
        let rem = Math.max(0, t.remaining_minutes - (lockedByTask[t.id] || 0));
        let lastDate = today.toISOString().slice(0, 10);
        while (rem > 0) {
          let placed = false;
          for (let i = 0; i < 7; i++) {
            const d = new Date(today.getTime() + i * 86400000).toISOString().slice(0, 10);
            if (dayCap[d] >= 15 && dayNext[d] < 23) {
              const chunk = Math.min(rem, dayCap[d], rem > 90 ? 90 : rem);
              blocks.push({
                task_id: t.id,
                title: t.title,
                importance: t.importance,
                scheduled_date: d,
                start_hour: Number(dayNext[d].toFixed(2)),
                duration_minutes: chunk,
                locked: false,
                notes: `AI scheduled (${t.importance})`,
              });
              dayCap[d] -= chunk;
              dayNext[d] += chunk / 60 + 0.25;
              rem -= chunk;
              lastDate = d;
              placed = true;
              break;
            }
          }
          if (!placed) break;
        }
        if (rem > 0) unscheduled_tasks.push({ task_id: t.id, title: t.title, unplaced_minutes: rem });
        else if (lastDate > (t.deadline || "").slice(0, 10)) at_risk_tasks.push({ task_id: t.id, title: t.title, deadline: t.deadline });
      });

    blocks.sort((a, b) => a.scheduled_date.localeCompare(b.scheduled_date) || a.start_hour - b.start_hour);
    return { blocks, at_risk_tasks, unscheduled_tasks, total_scheduled_minutes: blocks.reduce((s, b) => s + b.duration_minutes, 0) };
  }

  function loadDemo(db) {
    db.tasks = db.tasks.filter((t) => !t.is_demo);
    db.delay_logs = db.delay_logs.filter((d) => !d.is_demo);
    db.productivity_logs = db.productivity_logs.filter((p) => !p.is_demo);
    db.schedule_blocks = db.schedule_blocks.filter((b) => !b.is_demo);

    const hist = [
      ["Linear Algebra Problem Set 4", "Eigenvalues and projection proofs.", "Assignment", "MATH 240", -5, "High", 90, 115, 0],
      ["Operating Systems Lab 2: Process Scheduler", "Multi-level feedback queue in C.", "Lab", "CS 320", -4, "Critical", 120, 165, 1],
      ["Cognitive Psychology Chapter 6 Reading", "Working memory summary.", "Reading", "PSYC 201", -3, "Low", 45, 40, 0],
      ["Database Normalization Worksheet", "BCNF functional dependency proofs.", "Assignment", "CS 340", -2, "Medium", 60, 75, 0],
      ["Software Engineering Sprint Retrospective", "Document velocity and test coverage.", "Project", "CS 350", -1, "Medium", 45, 50, 0],
    ];
    hist.forEach(([title, desc, cat, course, off, imp, est, act, post]) => {
      const id = db.nextTaskId++;
      const comp = isoOffset(off, 16) + ":00";
      db.tasks.push({
        id, title, description: desc, category: cat, course, deadline: isoOffset(off, 23), importance: imp,
        estimated_minutes: est, actual_minutes: act, progress: 100, status: "completed",
        readiness_notes: true, readiness_docs: true, readiness_materials: true, readiness_notes_detail: "Completed",
        prerequisite_ids: [], postpone_count: post, is_demo: true, completed_at: comp,
      });
      db.productivity_logs.push({ id: db.nextProdId++, task_id: id, category: cat, importance: imp, estimated_minutes: est, actual_minutes: act, is_demo: true, completed_at: comp });
    });

    const overdueId = db.nextTaskId++;
    db.tasks.push({
      id: overdueId, title: "Submit Ethics Case Study Reflection", description: "900-word algorithmic fairness analysis.", category: "Assignment", course: "PHIL 210",
      deadline: isoOffset(-1, 2), importance: "High", estimated_minutes: 75, progress: 40, status: "pending",
      readiness_notes: true, readiness_docs: true, readiness_materials: true, readiness_notes_detail: "Rubric ready", prerequisite_ids: [], postpone_count: 2, is_demo: true,
    });
    const resId = db.nextTaskId++;
    db.tasks.push({
      id: resId, title: "AI Capstone Literature Research & Benchmarks", description: "Gather 6 papers and benchmark accuracy before building slides.", category: "Project", course: "CS 410",
      deadline: isoOffset(1, 10), importance: "Critical", estimated_minutes: 120, progress: 35, status: "pending",
      readiness_notes: true, readiness_docs: true, readiness_materials: true, readiness_notes_detail: "Library access verified", prerequisite_ids: [], postpone_count: 1, is_demo: true,
    });
    const presId = db.nextTaskId++;
    db.tasks.push({
      id: presId, title: "Prepare AI Capstone Presentation Slides", description: "14-slide deck summarizing benchmarks and architecture.", category: "Project", course: "CS 410",
      deadline: isoOffset(2, 9), importance: "Critical", estimated_minutes: 90, progress: 10, status: "pending",
      readiness_notes: true, readiness_docs: false, readiness_materials: true, readiness_notes_detail: "Needs research benchmarks", prerequisite_ids: [resId], postpone_count: 0, is_demo: true,
    });
    db.tasks.push({
      id: db.nextTaskId++, title: "Database Systems Midterm Practice Exam", description: "Timed past paper covering B+ Trees and isolation levels.", category: "Exam Prep", course: "CS 340",
      deadline: isoOffset(1, 14), importance: "Critical", estimated_minutes: 150, progress: 20, status: "pending",
      readiness_notes: true, readiness_docs: true, readiness_materials: true, readiness_notes_detail: "Past paper ready", prerequisite_ids: [], postpone_count: 0, is_demo: true,
    });
    const labId = db.nextTaskId++;
    db.tasks.push({
      id: labId, title: "Embedded Systems Arduino Sensor Calibration Lab", description: "Wire ultrasonic sensor and plot error curve.", category: "Lab", course: "ECE 220",
      deadline: isoOffset(3, 17), importance: "High", estimated_minutes: 110, progress: 0, status: "pending",
      readiness_notes: false, readiness_docs: false, readiness_materials: true, readiness_notes_detail: "Needs TA starter sketch", prerequisite_ids: [], postpone_count: 3, is_demo: true,
    });
    db.tasks.push({
      id: db.nextTaskId++, title: "Rehearse AI Capstone Presentation & Q&A", description: "Practice 10-minute demo talk.", category: "Project", course: "CS 410",
      deadline: isoOffset(2, 18), importance: "High", estimated_minutes: 45, progress: 0, status: "pending",
      readiness_notes: true, readiness_docs: true, readiness_materials: true, readiness_notes_detail: "", prerequisite_ids: [], postpone_count: 0, is_demo: true,
    });
    db.tasks.push({
      id: db.nextTaskId++, title: "Draft Scholarship Personal Statement", description: "", category: "Personal", course: "",
      deadline: isoOffset(5, 20), importance: "Medium", estimated_minutes: 0, progress: 15, status: "pending",
      readiness_notes: false, readiness_docs: true, readiness_materials: false, readiness_notes_detail: "", prerequisite_ids: [], postpone_count: 1, is_demo: true,
    });

    db.delay_logs.push(
      { id: db.nextDelayId++, task_id: labId, postponed_hours: 24, reason: "Missing lab datasheet", is_demo: true },
      { id: db.nextDelayId++, task_id: labId, postponed_hours: 24, reason: "Felt overwhelmed starting setup", is_demo: true },
      { id: db.nextDelayId++, task_id: overdueId, postponed_hours: 18, reason: "Underestimated reading time", is_demo: true }
    );
    db.profile.demo_mode = true;
    const scored = scoreAll(db);
    const plan = generateSchedule(scored, db.profile.daily_study_hours, db.profile.preferred_start_hour);
    db.schedule_blocks = plan.blocks.map((b) => ({ ...b, id: db.nextBlockId++, is_demo: true }));
    saveDB(db);
  }

  window.PriorityLocalEngine = {
    async handle(url, options = {}) {
      const method = (options.method || "GET").toUpperCase();
      const body = options.body ? JSON.parse(options.body) : {};
      const [path, queryStr] = url.split("?");
      const qs = new URLSearchParams(queryStr || "");
      const db = loadDB();

      if (method === "GET" && path === "/api/profile") {
        return { ...db.profile, llm_api_key: db.profile.llm_api_key ? "••••••••" : "" };
      }
      if (method === "PUT" && path === "/api/profile") {
        Object.keys(body).forEach((k) => {
          if (k === "llm_api_key" && body[k] === "••••••••") return;
          if (body[k] !== undefined) db.profile[k] = body[k];
        });
        saveDB(db);
        return { message: "Settings saved.", profile: db.profile };
      }
      if (method === "POST" && path === "/api/demo/load") {
        loadDemo(db);
        return { message: "Demo Mode activated with sample college tasks & history." };
      }
      if (method === "POST" && path === "/api/demo/clear") {
        db.tasks = db.tasks.filter((t) => !t.is_demo);
        db.delay_logs = db.delay_logs.filter((d) => !d.is_demo);
        db.productivity_logs = db.productivity_logs.filter((p) => !p.is_demo);
        db.schedule_blocks = db.schedule_blocks.filter((b) => !b.is_demo);
        db.profile.demo_mode = false;
        saveDB(db);
        return { message: "Demo Mode cleared. Only your real tasks remain." };
      }
      if (method === "POST" && path === "/api/reset") {
        localStorage.removeItem(STORAGE_KEY);
        return { message: "All tasks, schedules, and logs reset to a clean state." };
      }

      const scored = scoreAll(db);

      if (method === "GET" && path === "/api/dashboard") {
        const total = scored.length;
        const completed = scored.filter((t) => t.status === "completed").length;
        const pending = total - completed;
        const overdue = scored.filter((t) => t.is_overdue).length;
        const today = new Date();
        const weekly = [];
        for (let off = 6; off >= 0; off--) {
          const d = new Date(today.getTime() - off * 86400000);
          const dStr = d.toISOString().slice(0, 10);
          const done = db.tasks.filter((t) => t.status === "completed" && (t.completed_at || "").slice(0, 10) === dStr);
          const mins = done.reduce((s, t) => s + Number(t.actual_minutes || t.estimated_minutes || 0), 0);
          weekly.push({ date: dStr, label: d.toLocaleDateString([], { weekday: "short" }), completed_tasks: done.length, study_hours: Number((mins / 60).toFixed(2)) });
        }
        const pendingScored = scored.filter((t) => t.status !== "completed");
        const recs = [];
        if (total === 0) {
          recs.push({ type: "onboarding", title: "Add your first task or try Demo Mode", detail: "Priority AI computes real scores, dependency chains, and buffer dates once tasks are added.", action_label: "Add Task", action_target: "tasks" });
        } else {
          if (overdue > 0) {
            const ov = pendingScored.find((t) => t.is_overdue);
            recs.push({ type: "urgent", title: `Recover overdue task: ${ov.title}`, detail: `Overdue by ${Math.abs(ov.hours_until_deadline)}h. Prioritize ${ov.remaining_minutes}m recovery block.`, action_label: "Open Recovery Planner", action_target: "schedule" });
          }
          if (pendingScored[0]) {
            const top = pendingScored[0];
            recs.push({ type: "focus", title: `Start with '${top.title}' (Score ${top.priority_score})`, detail: `AI Confidence ${top.confidence.confidence_pct}%. Target buffer: ${top.buffer.recommended_target.replace("T", " ")}.`, action_label: "Simulate Impact", action_target: "lab" });
          }
        }
        return {
          counts: { total, completed, pending, overdue, completion_rate: total ? Number(((completed / total) * 100).toFixed(1)) : 0 },
          todays_priorities: pendingScored.slice(0, 4),
          upcoming_deadlines: [...pendingScored].sort((a, b) => a.deadline.localeCompare(b.deadline)).slice(0, 6),
          weekly_productivity: weekly,
          recommendations: recs,
          demo_mode: !!db.profile.demo_mode,
        };
      }

      if (method === "GET" && path === "/api/tasks") {
        let list = scored;
        const st = qs.get("status");
        const imp = qs.get("importance");
        const search = (qs.get("search") || "").trim().toLowerCase();
        if (st && st !== "all") list = st === "overdue" ? list.filter((t) => t.is_overdue) : list.filter((t) => t.status === st);
        if (imp && imp !== "all") list = list.filter((t) => t.importance === imp);
        if (search) list = list.filter((t) => t.title.toLowerCase().includes(search) || (t.description || "").toLowerCase().includes(search) || (t.course || "").toLowerCase().includes(search));
        return { tasks: list };
      }

      if (method === "POST" && path === "/api/tasks") {
        const id = db.nextTaskId++;
        db.tasks.push({ id, ...body, status: "pending", postpone_count: 0, is_demo: false });
        saveDB(db);
        const created = scoreAll(db).find((t) => t.id === id);
        return { message: "Task created successfully.", task: created };
      }

      const taskMatch = path.match(/^\/api\/tasks\/(\d+)$/);
      if (taskMatch) {
        const tid = Number(taskMatch[1]);
        const idx = db.tasks.findIndex((t) => t.id === tid);
        if (idx === -1) throw new Error("Task not found.");
        if (method === "PUT") {
          Object.assign(db.tasks[idx], body);
          if (db.tasks[idx].progress === 100 && body.status !== "pending") {
            db.tasks[idx].status = "completed";
            db.tasks[idx].completed_at = nowIso();
          } else if (body.status === "pending") {
            db.tasks[idx].completed_at = null;
          }
          saveDB(db);
          return { message: "Task updated successfully." };
        }
        if (method === "DELETE") {
          db.tasks.splice(idx, 1);
          saveDB(db);
          return { message: "Task deleted." };
        }
      }

      const compMatch = path.match(/^\/api\/tasks\/(\d+)\/complete$/);
      if (compMatch && method === "POST") {
        const tid = Number(compMatch[1]);
        const t = db.tasks.find((x) => x.id === tid);
        if (!t) throw new Error("Task not found.");
        const act = Number(body.actual_minutes || t.estimated_minutes || 60);
        t.status = "completed";
        t.progress = 100;
        t.actual_minutes = act;
        t.completed_at = nowIso();
        db.productivity_logs.push({ id: db.nextProdId++, task_id: tid, category: t.category || "General", importance: t.importance || "Medium", estimated_minutes: Math.max(15, t.estimated_minutes || act), actual_minutes: act, is_demo: !!t.is_demo, completed_at: t.completed_at });
        saveDB(db);
        return { message: `Marked '${t.title}' as completed (${act}m logged).` };
      }

      const postMatch = path.match(/^\/api\/tasks\/(\d+)\/postpone$/);
      if (postMatch && method === "POST") {
        const tid = Number(postMatch[1]);
        const t = db.tasks.find((x) => x.id === tid);
        if (!t) throw new Error("Task not found.");
        const hrs = Number(body.delay_hours || 24);
        const nd = new Date(parseDt(t.deadline).getTime() + hrs * 3600000);
        t.deadline = new Date(nd.getTime() - nd.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
        t.postpone_count = (t.postpone_count || 0) + 1;
        db.delay_logs.push({ id: db.nextDelayId++, task_id: tid, postponed_hours: hrs, reason: body.reason || "", is_demo: !!t.is_demo });
        saveDB(db);
        return { message: `Postponed '${t.title}' by ${hrs}h.` };
      }

      if (method === "GET" && path === "/api/intelligence/overview") {
        const pending = scored.filter((t) => t.status !== "completed");
        const conflicts = pending.length >= 2 ? {
          has_conflicts: true,
          candidates: pending.slice(0, 3).map((t) => ({ id: t.id, title: t.title, priority_score: t.priority_score, importance: t.importance, hours_until_deadline: t.hours_until_deadline, readiness_status: t.readiness.status, readiness_score: t.readiness.score, confidence_pct: t.confidence.confidence_pct })),
          winner_id: pending[0].id,
          explanation: `Complete '${pending[0].title}' first (score ${pending[0].priority_score}, due in ${pending[0].hours_until_deadline}h).`,
        } : { has_conflicts: false, explanation: "Add at least two pending tasks to compare conflicts." };

        const repeated = db.tasks.filter((t) => (t.postpone_count || 0) >= 1 && t.status !== "completed");
        return {
          scored_tasks: scored,
          dependencies: detectDependencies(db.tasks),
          productivity: predictProductivity(db.tasks, db.productivity_logs),
          delay_patterns: {
            total_postponements: db.tasks.reduce((s, t) => s + (t.postpone_count || 0), 0),
            total_delayed_hours: db.delay_logs.reduce((s, d) => s + Number(d.postponed_hours || 0), 0),
            top_friction_category: repeated[0]?.category || null,
            task_interventions: repeated.map((t) => ({ task_id: t.id, title: t.title, postpone_count: t.postpone_count, risk_level: t.postpone_count >= 3 ? "Chronic" : "Moderate", recommended_fix: "Break into 25-minute micro-milestones and complete missing notes first." })),
          },
          conflicts,
          daily_study_hours: db.profile.daily_study_hours,
        };
      }

      if (method === "POST" && path === "/api/intelligence/impact") {
        const t = scored.find((x) => x.id === Number(body.task_id));
        if (!t) throw new Error("Task not found.");
        const hrs = Number(body.delay_hours || 24);
        const cap = Number(db.profile.daily_study_hours || 5);
        const now = new Date();
        const simFinish = new Date(now.getTime() + hrs * 3600000 + t.remaining_minutes * 60000);
        const dl = parseDt(t.deadline);
        const margin = Number(((dl - simFinish) / 3600000).toFixed(1));
        const misses = margin < 0;
        const days = Array.from({ length: 5 }, (_, i) => new Date(now.getTime() + i * 86400000).toISOString().slice(0, 10));
        const before = Object.fromEntries(days.map((d) => [d, 0]));
        const after = Object.fromEntries(days.map((d) => [d, 0]));
        scored.filter((x) => x.status !== "completed").forEach((x) => {
          const wd = (x.deadline || "").slice(0, 10);
          const clampD = days.includes(wd) ? wd : days[0];
          const h = x.remaining_minutes / 60;
          before[clampD] += h;
          if (x.id === t.id) {
            const sd = simFinish.toISOString().slice(0, 10);
            after[days.includes(sd) ? sd : days[4]] += h;
          } else {
            after[clampD] += h;
          }
        });
        return {
          task_id: t.id, task_title: t.title, delay_hours: hrs,
          risk_level: misses ? "Critical" : margin < 12 ? "High" : "Moderate",
          hours_margin_after: margin, workload_spike_pct: Math.round((t.remaining_minutes / 60 / cap) * 100),
          impacts: [misses ? `Misses official deadline by ${Math.abs(margin)}h.` : `Leaves ${margin}h margin before official deadline.`],
          daily_comparison: days.map((d) => ({ date: d, before_hours: Number(before[d].toFixed(2)), after_hours: Number(after[d].toFixed(2)), capacity_hours: cap })),
        };
      }

      if (method === "POST" && path === "/api/intelligence/dependencies/link") {
        const dep = db.tasks.find((t) => t.id === Number(body.dependent_id));
        if (dep) {
          dep.prerequisite_ids = Array.from(new Set([...(dep.prerequisite_ids || []), Number(body.prerequisite_id)]));
          saveDB(db);
        }
        return { message: "Prerequisite linked." };
      }

      if (method === "POST" && path === "/api/intelligence/conflicts") {
        const ids = new Set((body.task_ids || []).map(Number));
        const cand = scored.filter((t) => t.status !== "completed" && (ids.size ? ids.has(t.id) : true)).slice(0, 4);
        if (cand.length < 2) return { has_conflicts: false, explanation: "Select at least 2 pending tasks." };
        return {
          has_conflicts: true,
          winner_id: cand[0].id,
          explanation: `Complete '${cand[0].title}' first because it leads with priority score ${cand[0].priority_score} and arrives ${cand[0].hours_until_deadline}h from deadline.`,
          candidates: cand.map((t) => ({ id: t.id, title: t.title, priority_score: t.priority_score, importance: t.importance, hours_until_deadline: t.hours_until_deadline, readiness_status: t.readiness.status, readiness_score: t.readiness.score, confidence_pct: t.confidence.confidence_pct })),
        };
      }

      if (method === "GET" && path === "/api/schedule") {
        if (db.schedule_blocks.length) return { blocks: db.schedule_blocks, at_risk_tasks: [], unscheduled_tasks: [] };
        return generateSchedule(scored, db.profile.daily_study_hours, db.profile.preferred_start_hour);
      }

      if (method === "POST" && path === "/api/schedule/generate") {
        const locked = db.schedule_blocks.filter((b) => b.locked);
        const plan = generateSchedule(scored, db.profile.daily_study_hours, db.profile.preferred_start_hour, locked);
        db.schedule_blocks = plan.blocks.map((b) => (b.id ? b : { ...b, id: db.nextBlockId++ }));
        saveDB(db);
        return { ...plan, blocks: db.schedule_blocks, message: "Schedule generated." };
      }

      if (method === "POST" && path === "/api/schedule/recover") {
        const locked = db.schedule_blocks.filter((b) => b.locked);
        const cap = Number(body.reduced_daily_hours || db.profile.daily_study_hours);
        const plan = generateSchedule(scored, cap, db.profile.preferred_start_hour, locked, Number(body.lost_hours_today || 0));
        db.schedule_blocks = plan.blocks.map((b) => (b.id ? b : { ...b, id: db.nextBlockId++ }));
        saveDB(db);
        return { ...plan, blocks: db.schedule_blocks, recovery_summary: `Reorganized ${db.schedule_blocks.length} study blocks after '${body.event_description}'.` };
      }

      if (method === "POST" && path === "/api/schedule/blocks") {
        const blk = { ...body, id: db.nextBlockId++, locked: true };
        db.schedule_blocks.push(blk);
        saveDB(db);
        return { message: "Schedule block added.", block: blk };
      }

      const blkMatch = path.match(/^\/api\/schedule\/blocks\/(\d+)$/);
      if (blkMatch) {
        const bid = Number(blkMatch[1]);
        const idx = db.schedule_blocks.findIndex((b) => b.id === bid);
        if (idx === -1) throw new Error("Block not found.");
        if (method === "PUT") {
          Object.assign(db.schedule_blocks[idx], body);
          saveDB(db);
          return { message: "Block updated.", block: db.schedule_blocks[idx] };
        }
        if (method === "DELETE") {
          db.schedule_blocks.splice(idx, 1);
          saveDB(db);
          return { message: "Block deleted." };
        }
      }

      if (method === "POST" && path === "/api/schedule/what-if") {
        const base = generateSchedule(scored, db.profile.daily_study_hours, db.profile.preferred_start_hour);
        const simTasks = [...db.tasks];
        if (body.new_task?.title) {
          simTasks.push({ id: -99, ...body.new_task, deadline: body.new_task.deadline || isoOffset(2, 0), status: "pending", progress: 0, readiness_notes: true, readiness_docs: true, readiness_materials: true });
        }
        const simScored = scoreAll({ ...db, tasks: simTasks });
        const simPlan = generateSchedule(simScored, Math.max(1, db.profile.daily_study_hours + Number(body.capacity_delta_hours || 0)), db.profile.preferred_start_hour);
        if (body.apply_changes && body.new_task?.title) {
          db.tasks.push({
            id: db.nextTaskId++,
            category: body.new_task.category || "Assignment",
            course: body.new_task.course || "",
            description: body.new_task.description || "",
            ...body.new_task,
            deadline: body.new_task.deadline || isoOffset(2, 0),
            status: "pending",
            progress: 0,
            postpone_count: 0,
            prerequisite_ids: [],
            readiness_notes: true,
            readiness_docs: true,
            readiness_materials: true,
          });
          db.schedule_blocks = simPlan.blocks.map((b) => ({ ...b, id: db.nextBlockId++ }));
          saveDB(db);
        }
        return {
          verdict: simPlan.at_risk_tasks.length > base.at_risk_tasks.length ? "Overloaded / At Risk" : "Feasible",
          baseline_total_hours: Number((base.total_scheduled_minutes / 60).toFixed(2)),
          simulated_total_hours: Number((simPlan.total_scheduled_minutes / 60).toFixed(2)),
          baseline_at_risk_count: base.at_risk_tasks.length,
          simulated_at_risk_count: simPlan.at_risk_tasks.length,
          applied: !!body.apply_changes,
        };
      }

      if (method === "GET" && path === "/api/chat") return { messages: db.chat_messages };
      if (method === "DELETE" && path === "/api/chat") { db.chat_messages = []; saveDB(db); return { message: "Cleared." }; }
      if (method === "POST" && path === "/api/chat") {
        const q = (body.message || "").trim();
        const ql = q.toLowerCase();
        db.chat_messages.push({ id: db.nextChatId++, role: "user", content: q, metadata: {} });
        const pending = scored.filter((t) => t.status !== "completed");
        let reply = "";
        let action = { label: "Open AI Decision Lab", view: "lab" };
        if (!pending.length) {
          reply = "You have 0 pending tasks. Add a task or enable Demo Mode so I can analyze your priorities.";
          action = { label: "Go to Task Management", view: "tasks" };
        } else {
          const actionable = pending.filter((t) => !t.readiness.blocked_prerequisites.length);
          const top = actionable[0] || pending[0];
          if (/postpone|delay|skip|what happens if/.test(ql)) {
            const margin = Number(((parseDt(top.deadline) - new Date(Date.now() + 24 * 3600000 + top.remaining_minutes * 60000)) / 3600000).toFixed(1));
            reply = `### Postponement Impact: **${top.title}** (+24h)\n- **Margin After Delay:** ${margin}h before official deadline (${top.deadline.replace("T", " ")})\n- **Target Buffer:** ${top.buffer.recommended_target.replace("T", " ")}\n- **Recommendation:** Lock a 25-minute starter session today instead of delaying the full task.`;
          } else if (/reorganize|reschedule|schedule|divide|study time|lost/.test(ql)) {
            const plan = generateSchedule(scored, db.profile.daily_study_hours, db.profile.preferred_start_hour);
            const todayIso = new Date().toISOString().slice(0, 10);
            const todayBlocks = plan.blocks.filter((b) => b.scheduled_date === todayIso);
            reply = `### Personalized Study Plan (${db.profile.daily_study_hours}h/day)\n` +
              (todayBlocks.length
                ? todayBlocks.map((b) => `- **${Math.floor(b.start_hour)}:${String(Math.round((b.start_hour % 1) * 60)).padStart(2, "0")}** — **${b.title}** (${b.duration_minutes} min)`).join("\n")
                : "Today's window is full; your highest-priority blocks start tomorrow morning.");
            action = { label: "Open Schedule & Recovery", view: "schedule" };
          } else if (/depend|ready|readiness|block|missing/.test(ql)) {
            const deps = detectDependencies(db.tasks);
            const blocked = pending.filter((t) => t.readiness.status !== "Ready");
            reply = `### Readiness & Dependency Check\n` +
              (deps.hidden_suggestions[0] ? `- **Hidden Dependency:** ${deps.hidden_suggestions[0].reason} (${deps.hidden_suggestions[0].confidence}% confidence).\n` : "") +
              (blocked.length ? blocked.slice(0, 3).map((b) => `- **${b.title}** (${b.readiness.status}, ${b.readiness.score}%) — missing: ${b.readiness.missing_items.join(", ")}`).join("\n") : "- All pending tasks are ready to start.");
          } else {
            reply = `### Priority AI Recommendation: **${top.title}**\n- **Score:** ${top.priority_score}/100 | **Confidence:** ${top.confidence.confidence_pct}% (${top.confidence.confidence_level})\n- **Why first:** ${top.priority_reasons.join("; ") || "Highest urgency & importance"}\n- **Buffer Target:** ${top.buffer.recommended_target.replace("T", " ")}`;
          }
        }
        const meta = { engine: "Priority AI Static Browser Engine", suggested_action: action };
        db.chat_messages.push({ id: db.nextChatId++, role: "assistant", content: reply, metadata: meta });
        saveDB(db);
        return { reply, ...meta };
      }

      throw new Error(`Unsupported route in static mode: ${method} ${path}`);
    },
  };
})();
