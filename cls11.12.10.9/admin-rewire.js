(() => {
  if (window.location.protocol === 'file:') {
    const fileName = window.location.pathname.split('/').pop() || '';
    window.location.replace(`http://127.0.0.1:5000/${fileName}`);
    return;
  }

  const API_BASE = (
    (window.APP_CONFIG && window.APP_CONFIG.API_BASE) ||
    window.API_BASE ||
    window.location.origin
  ).replace(/\/+$/, '');
  const LOGIN_PATH = (window.APP_CONFIG && window.APP_CONFIG.LOGIN_PATH) || '/mylogin';
  const byId = (id) => document.getElementById(id);

  const CLASS_OPTIONS = [
    { key: 'class9', label: 'Class 9' },
    { key: 'class10', label: 'Class 10' },
    { key: 'class11', label: 'Class 11' },
    { key: 'class12', label: 'Class 12' },
  ];
  const SUBJECT_OPTIONS = [{ key: 'subject1' }, { key: 'subject2' }, { key: 'subject3' }, { key: 'subject4' }];

  let csrfToken = '';
  let uploadUnlocked = false;
  let isAuthed = false;
  let subjectNames = {};
  const categoryMeta = {};
  const categories = [];

  const authGateStyle = byId('admin-auth-gate-style');
  const authStatusEl = byId('auth-status');
  const classSelectEl = byId('class-select');
  const subjectSelectEl = byId('subject-select');
  const filesClassFilterEl = byId('files-class-filter');
  const subjectNamesClassEl = byId('subject-names-class');
  const saveSubjectNamesBtn = byId('save-subject-names');
  const subjectNamesMsgEl = byId('subject-names-msg');
  const uploadTargetChip = byId('upload-target-chip');
  const kpiTotalFiles = byId('kpi-total-files');
  const kpiTrashFiles = byId('kpi-trash-files');
  const kpiLastSync = byId('kpi-last-sync');
  const kpiUploadLock = byId('kpi-upload-lock');

  function revealAdminPage() {
    if (authGateStyle) authGateStyle.remove();
    document.body.style.opacity = '1';
    document.body.style.visibility = 'visible';
  }

  function toast(msg) {
    const t = byId('admin-toast');
    if (!t) return;
    t.textContent = msg || '';
    t.className = 'admin-toast show';
    setTimeout(() => t.classList.remove('show'), 2500);
  }

  function readLocalSubjectNames() {
    try {
      return JSON.parse(localStorage.getItem('subject_names_overrides') || '{}') || {};
    } catch (_e) {
      return {};
    }
  }

  function writeLocalSubjectNames(next) {
    try {
      localStorage.setItem('subject_names_overrides', JSON.stringify(next || {}));
    } catch (_e) {}
  }

  const defaultSubjectLabel = (subjectKey) => {
    const m = (subjectKey || '').match(/subject(\d+)/);
    return `Subject ${m ? m[1] : ''}`.trim();
  };
  const getSubjectLabel = (cls, subjectKey) => (subjectNames[cls] && subjectNames[cls][subjectKey]) || defaultSubjectLabel(subjectKey);

  function setSubjectNamesMsg(text, isError = false) {
    if (!subjectNamesMsgEl) return;
    subjectNamesMsgEl.textContent = text || '';
    subjectNamesMsgEl.style.color = isError ? '#b91c1c' : '';
  }

  function updateSyncTime() {
    if (kpiLastSync) kpiLastSync.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  function setUploadState() {
    const uploadBtn = byId('upload-btn');
    const uploadMsg = byId('upload-msg');
    if (uploadBtn) uploadBtn.style.display = uploadUnlocked ? 'inline-block' : 'none';
    if (kpiUploadLock) kpiUploadLock.textContent = uploadUnlocked ? 'Unlocked' : 'Locked';
    if (uploadMsg && !uploadUnlocked) uploadMsg.textContent = 'Upload is locked. Enter password and click Unlock Upload.';
  }

  function updateUploadTargetChip() {
    if (!uploadTargetChip || !classSelectEl || !subjectSelectEl) return;
    const classLabel = classSelectEl.options[classSelectEl.selectedIndex]?.text || classSelectEl.value;
    const subjectLabel = subjectSelectEl.options[subjectSelectEl.selectedIndex]?.text || subjectSelectEl.value;
    uploadTargetChip.textContent = `Target: ${classLabel} - ${subjectLabel}`;
  }

  async function checkAuth() {
    try {
      const res = await fetch(`${API_BASE}/api/auth`, { credentials: 'same-origin' });
      const j = await res.json().catch(() => ({}));
      isAuthed = !!j.authenticated;
      csrfToken = j.csrf_token || '';
      uploadUnlocked = !!j.upload_unlocked;
      setUploadState();
      return isAuthed;
    } catch (_e) {
      isAuthed = false;
      csrfToken = '';
      uploadUnlocked = false;
      setUploadState();
      return false;
    }
  }

  async function loadSubjectNames() {
    subjectNames = {};
    try {
      const res = await fetch(`${API_BASE}/api/subjects`, { credentials: 'same-origin' });
      const j = await res.json().catch(() => ({}));
      subjectNames = (j && j.subjects) || {};
    } catch (_e) {}
    const local = readLocalSubjectNames();
    Object.keys(local).forEach((cls) => {
      subjectNames[cls] = { ...(subjectNames[cls] || {}), ...(local[cls] || {}) };
    });
  }

  function renderSubjectSelectLabels() {
    if (!classSelectEl || !subjectSelectEl) return;
    const cls = classSelectEl.value || 'class9';
    Array.from(subjectSelectEl.options).forEach((opt) => {
      opt.textContent = getSubjectLabel(cls, opt.value);
    });
  }

  function fillSubjectNameEditor() {
    if (!subjectNamesClassEl) return;
    const cls = subjectNamesClassEl.value || 'class9';
    SUBJECT_OPTIONS.forEach((subject) => {
      const input = byId(`name-${subject.key}`);
      if (input) input.value = getSubjectLabel(cls, subject.key);
    });
  }

  function collectSubjectNamesForClass(cls) {
    const out = {};
    SUBJECT_OPTIONS.forEach((subject) => {
      const input = byId(`name-${subject.key}`);
      const value = ((input?.value || '').trim() || getSubjectLabel(cls, subject.key)).replace(/\s+/g, ' ').slice(0, 60);
      if (input && !input.value.trim()) input.value = value;
      out[subject.key] = value;
    });
    return out;
  }

  async function saveSubjectNameCompat(cls, subjectKey, name) {
    const body = JSON.stringify({ class: cls, subject: subjectKey, name });
    const resp = await fetch(`${API_BASE}/api/subjects`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'content-type': 'application/json', 'X-CSRF-Token': csrfToken },
      body
    });
    if (resp.ok) return resp;
    if (resp.status !== 404 && resp.status !== 405) return resp;
    return fetch(`${API_BASE}/api/subjects/set`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'content-type': 'application/json', 'X-CSRF-Token': csrfToken },
      body
    });
  }

  function buildFileSections() {
    const sections = byId('files-sections');
    if (!sections) return;
    sections.innerHTML = '';
    categories.length = 0;
    Object.keys(categoryMeta).forEach((k) => delete categoryMeta[k]);
    CLASS_OPTIONS.forEach((cls) => {
      SUBJECT_OPTIONS.forEach((subject) => {
        const category = `${cls.key}_${subject.key}`;
        categories.push(category);
        const section = document.createElement('div');
        section.className = 'admin-file-section';
        section.dataset.classKey = cls.key;
        const head = document.createElement('div');
        head.className = 'admin-file-section-header';
        const title = document.createElement('span');
        title.textContent = `${cls.label} - ${getSubjectLabel(cls.key, subject.key)}`;
        const count = document.createElement('span');
        count.className = 'admin-file-count';
        count.textContent = '0';
        head.appendChild(title);
        head.appendChild(count);
        const ul = document.createElement('ul');
        ul.className = 'admin-file-list';
        ul.innerHTML = '<li class="admin-list-state">Loading...</li>';
        section.appendChild(head);
        section.appendChild(ul);
        sections.appendChild(section);
        categoryMeta[category] = { list: ul, count };
      });
    });
  }

  function applyFilesFilter() {
    const selected = (filesClassFilterEl?.value || 'class9').toLowerCase();
    Object.values(categoryMeta).forEach((meta) => {
      const section = meta.list.closest('.admin-file-section');
      const classKey = (section?.dataset.classKey || '').toLowerCase();
      if (section) section.style.display = (selected === 'all' || classKey === selected) ? '' : 'none';
    });
  }

  async function fetchFiles() {
    Object.values(categoryMeta).forEach((meta) => { meta.list.innerHTML = '<li class="admin-list-state">Loading...</li>'; });
    try {
      const res = await fetch(`${API_BASE}/api/files`, { credentials: 'same-origin' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error('files');
      const files = data.files || [];
      const groups = {};
      let total = 0;
      files.forEach((f) => {
        const key = f.category || 'general';
        if (!groups[key]) groups[key] = [];
        groups[key].push(f);
        total += 1;
      });
      categories.forEach((category) => {
        const meta = categoryMeta[category];
        if (!meta) return;
        const items = groups[category] || [];
        meta.list.innerHTML = items.length ? '' : '<li class="admin-list-state">No files</li>';
        items.slice(0, 4).forEach((f) => {
          const li = document.createElement('li');
          li.className = 'admin-file-item';

          const nameDiv = document.createElement('div');
          nameDiv.className = 'admin-file-name';
          const link = document.createElement('a');
          link.href = f.url;
          link.target = '_blank';
          link.rel = 'noopener';
          link.className = 'admin-file-link';
          link.title = f.name;
          link.textContent = f.name;
          nameDiv.appendChild(link);

          const actions = document.createElement('div');
          actions.className = 'admin-file-actions';
          if (isAuthed) {
            const delBtn = document.createElement('button');
            delBtn.className = 'admin-btn danger';
            delBtn.textContent = 'Delete';
            delBtn.addEventListener('click', async () => {
              if (!confirm(`Move "${f.name}" to trash?`)) return;
              try {
                const resp = await fetch(`${API_BASE}/api/delete`, {
                  method: 'POST',
                  credentials: 'same-origin',
                  headers: { 'content-type': 'application/json', 'X-CSRF-Token': csrfToken },
                  body: JSON.stringify({ category: f.category, filename: f.name })
                });
                if (!resp.ok) throw new Error('delete');
                toast('Moved to trash');
                await Promise.all([fetchFiles(), loadTrash()]);
              } catch (_e) {
                toast('Delete failed');
              }
            });
            actions.appendChild(delBtn);
          }

          li.appendChild(nameDiv);
          li.appendChild(actions);
          meta.list.appendChild(li);
        });
        const info = document.createElement('li');
        info.className = 'admin-file-more';
        info.textContent = `${items.length}/4 files uploaded`;
        meta.list.appendChild(info);
        meta.count.textContent = String(items.length);
      });
      if (kpiTotalFiles) kpiTotalFiles.textContent = String(total);
      updateSyncTime();
      applyFilesFilter();
    } catch (_e) {
      Object.values(categoryMeta).forEach((meta) => { meta.list.innerHTML = '<li class="admin-list-state admin-list-error">Error loading files</li>'; });
      if (kpiTotalFiles) kpiTotalFiles.textContent = '-';
    }
  }

  async function loadTrash() {
    const ul = byId('trash-ul');
    if (!ul) return;
    ul.innerHTML = '<li class="admin-list-empty">Loading...</li>';
    try {
      const res = await fetch(`${API_BASE}/api/trash`, { credentials: 'same-origin' });
      const j = await res.json().catch(() => ({}));
      const trash = j.trash || [];
      ul.innerHTML = trash.length ? '' : '<li class="admin-list-empty">No deleted files</li>';
      if (kpiTrashFiles) kpiTrashFiles.textContent = String(trash.length);
      trash.forEach((t) => {
        const li = document.createElement('li');
        li.className = 'admin-file-item';

        const nameDiv = document.createElement('div');
        nameDiv.className = 'admin-file-name';
        const main = document.createElement('div');
        main.className = 'admin-file-main';
        main.textContent = t.original_name;
        const meta = document.createElement('small');
        meta.className = 'admin-file-meta';
        meta.textContent = `${new Date((t.deleted_at || 0) * 1000).toLocaleString()} [${t.category}]`;
        nameDiv.appendChild(main);
        nameDiv.appendChild(meta);

        const actions = document.createElement('div');
        actions.className = 'admin-file-actions';

        const restore = document.createElement('button');
        restore.className = 'admin-btn success';
        restore.textContent = 'Restore';
        restore.addEventListener('click', async () => {
          try {
            const resp = await fetch(`${API_BASE}/api/restore`, {
              method: 'POST',
              credentials: 'same-origin',
              headers: { 'content-type': 'application/json', 'X-CSRF-Token': csrfToken },
              body: JSON.stringify({ stored_name: t.stored_name, category: t.category })
            });
            if (!resp.ok) throw new Error('restore');
            toast('Restored');
            await Promise.all([fetchFiles(), loadTrash()]);
          } catch (_e) {
            toast('Restore failed');
          }
        });

        const del = document.createElement('button');
        del.className = 'admin-btn danger';
        del.textContent = 'Delete';
        del.addEventListener('click', async () => {
          if (!confirm('Permanently delete?')) return;
          try {
            const resp = await fetch(`${API_BASE}/api/trash/empty`, {
              method: 'POST',
              credentials: 'same-origin',
              headers: { 'content-type': 'application/json', 'X-CSRF-Token': csrfToken },
              body: JSON.stringify({ stored_name: t.stored_name, category: t.category })
            });
            if (!resp.ok) throw new Error('trash-del');
            toast('Permanently deleted');
            await loadTrash();
          } catch (_e) {
            toast('Delete failed');
          }
        });

        actions.appendChild(restore);
        actions.appendChild(del);
        li.appendChild(nameDiv);
        li.appendChild(actions);
        ul.appendChild(li);
      });
    } catch (_e) {
      ul.innerHTML = '<li class="admin-list-empty admin-list-error">Error loading trash</li>';
      if (kpiTrashFiles) kpiTrashFiles.textContent = '-';
    }
  }

  function bindEvents() {
    const refreshBtn = byId('refresh-btn');
    if (refreshBtn) refreshBtn.addEventListener('click', () => {
      fetchFiles();
      loadTrash();
    });

    if (classSelectEl) classSelectEl.addEventListener('change', () => {
      renderSubjectSelectLabels();
      updateUploadTargetChip();
      if (filesClassFilterEl) filesClassFilterEl.value = classSelectEl.value;
      applyFilesFilter();
      fetchFiles();
    });
    if (subjectSelectEl) subjectSelectEl.addEventListener('change', updateUploadTargetChip);
    if (filesClassFilterEl) filesClassFilterEl.addEventListener('change', applyFilesFilter);
    if (subjectNamesClassEl) subjectNamesClassEl.addEventListener('change', fillSubjectNameEditor);

    if (saveSubjectNamesBtn) saveSubjectNamesBtn.addEventListener('click', async () => {
      if (!subjectNamesClassEl) return;
      const cls = subjectNamesClassEl.value || 'class9';
      const namesForClass = collectSubjectNamesForClass(cls);
      setSubjectNamesMsg('');
      saveSubjectNamesBtn.disabled = true;
      try {
        const authedNow = await checkAuth();
        if (!authedNow || !csrfToken) {
          setSubjectNamesMsg('Session expired. Please login again.', true);
          return;
        }
        let hadServerError = false;
        for (const subject of SUBJECT_OPTIONS) {
          const name = namesForClass[subject.key] || getSubjectLabel(cls, subject.key);
          const resp = await saveSubjectNameCompat(cls, subject.key, name);
          if (!resp.ok) {
            hadServerError = true;
            setSubjectNamesMsg(`Saved locally (server error on ${subject.key})`);
            break;
          }
        }
        // Always persist locally so class pages can reflect latest names immediately.
        const local = readLocalSubjectNames();
        local[cls] = { ...(local[cls] || {}), ...namesForClass };
        writeLocalSubjectNames(local);
        await loadSubjectNames();
        renderSubjectSelectLabels();
        fillSubjectNameEditor();
        buildFileSections();
        applyFilesFilter();
        updateUploadTargetChip();
        fetchFiles();
        if (!hadServerError) setSubjectNamesMsg('Subject names saved');
      } catch (_e) {
        const local = readLocalSubjectNames();
        local[cls] = { ...(local[cls] || {}), ...namesForClass };
        writeLocalSubjectNames(local);
        await loadSubjectNames();
        renderSubjectSelectLabels();
        fillSubjectNameEditor();
        buildFileSections();
        applyFilesFilter();
        updateUploadTargetChip();
        fetchFiles();
        setSubjectNamesMsg('Saved locally (server save unavailable)');
      } finally {
        saveSubjectNamesBtn.disabled = false;
      }
    });

    const unlockBtn = byId('unlock-upload');
    if (unlockBtn) unlockBtn.addEventListener('click', async () => {
      const pass = (byId('admin-pass')?.value || '').trim();
      const msg = byId('auth-msg');
      if (!msg) return;
      msg.textContent = '';
      if (!pass) {
        msg.textContent = 'Enter password first';
        return;
      }
      try {
        const resp = await fetch(`${API_BASE}/api/upload/unlock`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'content-type': 'application/json', 'X-CSRF-Token': csrfToken },
          body: JSON.stringify({ password: pass })
        });
        const j = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          msg.textContent = j.error || 'Unlock failed';
          return;
        }
        uploadUnlocked = true;
        setUploadState();
        msg.textContent = 'Upload unlocked';
      } catch (_e) {
        msg.textContent = 'Unlock error';
      }
    });

    const showBtn = byId('admin-show');
    if (showBtn) showBtn.addEventListener('click', () => {
      const p = byId('admin-pass');
      if (!p) return;
      p.type = p.type === 'password' ? 'text' : 'password';
      showBtn.textContent = p.type === 'password' ? 'Show' : 'Hide';
    });

    const uploadBtn = byId('upload-btn');
    if (uploadBtn) uploadBtn.addEventListener('click', async () => {
      const input = byId('file-input');
      const msg = byId('upload-msg');
      if (!msg) return;
      msg.textContent = '';
      if (!uploadUnlocked) return void (msg.textContent = 'Upload is locked. Unlock first.');
      if (!input || !input.files.length) return void (msg.textContent = 'Select a file');
      const ext = (input.files[0].name.split('.').pop() || '').toLowerCase();
      if (!['pdf', 'docx'].includes(ext)) return void (msg.textContent = 'Only PDF or DOCX allowed');
      const cat = `${classSelectEl?.value || 'class9'}_${subjectSelectEl?.value || 'subject1'}`;
      const fd = new FormData();
      fd.append('category', cat);
      fd.append('file', input.files[0]);
      try {
        const resp = await fetch(`${API_BASE}/api/upload`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'X-CSRF-Token': csrfToken },
          body: fd
        });
        const j = await resp.json().catch(() => ({}));
        if (!resp.ok) return void (msg.textContent = `Upload failed: ${j.error || 'Unknown error'}`);
        msg.textContent = `Uploaded: ${j.filename || input.files[0].name}`;
        input.value = '';
        toast('File uploaded');
        fetchFiles();
      } catch (_e) {
        msg.textContent = 'Upload error';
      }
    });

    const emptyTrashBtn = byId('empty-trash');
    if (emptyTrashBtn) emptyTrashBtn.addEventListener('click', async () => {
      if (!confirm('Permanently delete all items in recycle bin?')) return;
      try {
        const res = await fetch(`${API_BASE}/api/trash`, { credentials: 'same-origin' });
        const j = await res.json().catch(() => ({}));
        const items = j.trash || [];
        if (!items.length) return void toast('Recycle bin is already empty');
        let deleted = 0;
        for (const t of items) {
          const r = await fetch(`${API_BASE}/api/trash/empty`, {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'content-type': 'application/json', 'X-CSRF-Token': csrfToken },
            body: JSON.stringify({ stored_name: t.stored_name, category: t.category })
          });
          if (r.ok) deleted += 1;
        }
        toast(deleted === items.length ? 'Deleted all recycle bin items' : `Deleted ${deleted}/${items.length} items`);
        loadTrash();
      } catch (_e) {
        toast('Delete failed');
      }
    });
  }

  async function init() {
    const tabVerified = sessionStorage.getItem('admin_tab_verified') === '1';
    if (!tabVerified) {
      window.location.replace(LOGIN_PATH);
      return;
    }
    revealAdminPage();
    if (authStatusEl) authStatusEl.textContent = 'Checking session...';
    const authed = await checkAuth();
    if (!authed) {
      window.location.replace(LOGIN_PATH);
      return;
    }
    sessionStorage.removeItem('admin_tab_verified');
    if (authStatusEl) {
      authStatusEl.textContent = 'Signed in';
      authStatusEl.className = 'admin-status';
    }

    await loadSubjectNames();
    renderSubjectSelectLabels();
    fillSubjectNameEditor();
    buildFileSections();
    if (filesClassFilterEl && classSelectEl) filesClassFilterEl.value = classSelectEl.value;
    applyFilesFilter();
    updateUploadTargetChip();
    bindEvents();
    await Promise.all([fetchFiles(), loadTrash()]);
  }

  init().catch((err) => {
    console.error('Admin init failed:', err);
    revealAdminPage();
    if (authStatusEl) {
      authStatusEl.textContent = 'Load error. Refresh page.';
      authStatusEl.className = 'admin-status signed-out';
    }
  });
})();
