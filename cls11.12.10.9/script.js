document.addEventListener('DOMContentLoaded', () => {
  try {
  // Cleanup old PWA artifacts so normal refresh always loads latest assets.
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.getRegistrations().then((regs) => {
      regs.forEach((r) => r.unregister());
    }).catch(() => {});
  }
  if ('caches' in window) {
    caches.keys().then((keys) => {
      keys.forEach((k) => caches.delete(k));
    }).catch(() => {});
  }

  document.body.classList.add('page-loaded');
  if (window.location.protocol === 'file:') {
    const fileName = window.location.pathname.split('/').pop() || '';
    const target = `http://127.0.0.1:5000/${fileName}`;
    window.location.replace(target);
    return;
  }

  const API_BASE = (
    (window.APP_CONFIG && window.APP_CONFIG.API_BASE) ||
    window.API_BASE ||
    (window.location.protocol === 'file:' ? 'http://127.0.0.1:5000' : window.location.origin)
  ).replace(/\/+$/, '');
  window.API_BASE = API_BASE;
  // Scroll effect (guarded)
  const navbar = document.querySelector('.navbar');
  if (navbar) {
    window.addEventListener('scroll', () => {
      navbar.classList.toggle('scrolled', window.scrollY > 50);
    });
  }

  // Hamburger menu (guarded)
  const hamburger = document.querySelector('.hamburger');
  const navLinks = document.querySelector('.nav-links');
  if (hamburger && navLinks) {
    let mobileScrollY = 0;
    const isDirectMobileNav = () => (
      window.innerWidth <= 820 && window.getComputedStyle(hamburger).display === 'none'
    );

    const lockMobileScroll = () => {
      if (window.innerWidth > 820) return;
      if (document.body.classList.contains('mobile-nav-open')) return;
      mobileScrollY = window.scrollY || window.pageYOffset || 0;
      document.body.style.position = 'fixed';
      document.body.style.top = `-${mobileScrollY}px`;
      document.body.style.left = '0';
      document.body.style.right = '0';
      document.body.style.width = '100%';
      document.body.classList.add('mobile-nav-open');
    };

    const unlockMobileScroll = () => {
      if (!document.body.classList.contains('mobile-nav-open')) return;
      document.body.classList.remove('mobile-nav-open');
      document.body.style.position = '';
      document.body.style.top = '';
      document.body.style.left = '';
      document.body.style.right = '';
      document.body.style.width = '';
      window.scrollTo(0, mobileScrollY);
    };

    const closeMobileNav = () => {
      hamburger.classList.remove('active');
      if (!isDirectMobileNav()) {
        navLinks.classList.remove('active');
      }
      unlockMobileScroll();
      const dropdown = document.querySelector('.dropdown');
      if (dropdown) dropdown.classList.remove('active');
    };

    hamburger.addEventListener('click', () => {
      if (isDirectMobileNav()) return;
      hamburger.classList.toggle('active');
      navLinks.classList.toggle('active');
      if (navLinks.classList.contains('active')) {
        lockMobileScroll();
      } else {
        unlockMobileScroll();
      }
      // close dropdown when closing nav
      const dropdown = document.querySelector('.dropdown');
      if (!navLinks.classList.contains('active') && dropdown) {
        dropdown.classList.remove('active');
      }
    });

    navLinks.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', () => {
        if (link.classList.contains('dropdown-trigger')) {
          return;
        }
        if (isDirectMobileNav()) {
          return;
        }
        if (window.innerWidth <= 820) {
          closeMobileNav();
        }
      });
    });

    // Close menu when tapping outside.
    document.addEventListener('click', (e) => {
      if (isDirectMobileNav()) return;
      if (window.innerWidth > 820) return;
      if (!navLinks.classList.contains('active')) return;
      const insideNav = navLinks.contains(e.target) || hamburger.contains(e.target);
      if (!insideNav) closeMobileNav();
    });

    // Ensure menu state resets when viewport changes.
    window.addEventListener('resize', () => {
      if (window.innerWidth > 820) closeMobileNav();
      if (isDirectMobileNav()) {
        navLinks.classList.add('active');
        unlockMobileScroll();
      }
    });

    if (isDirectMobileNav()) {
      navLinks.classList.add('active');
      unlockMobileScroll();
    }
  }

  // Mobile dropdown and accessibility (always attach, act only on small screens)
  const dropdownTrigger = document.querySelector('.dropdown-trigger');
  const dropdown = document.querySelector('.dropdown');
  if (dropdownTrigger && dropdown) {
    const toggleDropdownIfMobile = (e) => {
      if (window.innerWidth <= 820) {
        e.preventDefault();
        e.stopPropagation();
        dropdown.classList.toggle('active');
      }
    };

    dropdownTrigger.addEventListener('click', toggleDropdownIfMobile);

    // keyboard support (Enter / Space)
    dropdownTrigger.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        toggleDropdownIfMobile(e);
      }
    });

    // click outside to close (mobile)
    document.addEventListener('click', (e) => {
      if (window.innerWidth <= 820 && dropdown.classList.contains('active')) {
        if (!dropdown.contains(e.target)) {
          dropdown.classList.remove('active');
        }
      }
    });
  }

  // Theme toggle (guarded)
  const themeToggle = document.getElementById('theme-toggle');
  const body = document.body;
  if (themeToggle && body) {
    const savedTheme = localStorage.getItem('theme');
    if (savedTheme === 'dark') {
      body.classList.add('dark');
      body.classList.remove('light');
      themeToggle.checked = true;
    } else {
      body.classList.add('light');
      body.classList.remove('dark');
      themeToggle.checked = false;
    }

    themeToggle.addEventListener('change', () => {
      if (themeToggle.checked) {
        body.classList.add('dark');
        body.classList.remove('light');
        localStorage.setItem('theme', 'dark');
      } else {
        body.classList.add('light');
        body.classList.remove('dark');
        localStorage.setItem('theme', 'light');
      }
    });
  }

  /* ----------------------
     Animated hero & quotes
     ---------------------- */
  const quoteEl = document.getElementById('quote');
  const isHomePage = window.location.pathname === '/' || window.location.pathname.endsWith('/index.html');
  const heroTitle = document.querySelector('.hero-title');

  async function fetchQuote() {
    try {
      const res = await fetch(`${API_BASE}/api/quote`);
      if (!res.ok) throw new Error('Network');
      const data = await res.json();
      return data.quote;
    } catch (err) {
      return 'Keep learning - small steps every day.';
    }
  }

  async function showQuote(animated = true) {
    const text = await fetchQuote();
    if (!quoteEl) return;

    if (animated) {
      quoteEl.style.opacity = '0';
      setTimeout(() => {
        quoteEl.textContent = `"${text}"`;
        quoteEl.style.opacity = '1';
      }, 250);
    } else {
      quoteEl.textContent = `"${text}"`;
    }
  }

  if (quoteEl && isHomePage) {
    // load first quote then rotate automatically on home only
    showQuote(false);
    setInterval(() => showQuote(), 9000);
  }

  // subtle title entrance
  if (heroTitle) {
    heroTitle.classList.add('reveal');
    setTimeout(() => heroTitle.classList.add('float'), 700);
  }

  // Mobile tap feedback so button press is clearly visible
  document.addEventListener('pointerdown', (e) => {
    if (e.pointerType !== 'touch') return;
    const target = e.target.closest('button, .quote-btn, .admin-btn, a.quote-btn, a.admin-btn');
    if (!target) return;
    target.classList.remove('tap-feedback');
    void target.offsetWidth;
    target.classList.add('tap-feedback');
  });
  document.addEventListener('animationend', (e) => {
    const el = e.target;
    if (el && el.classList && el.classList.contains('tap-feedback')) {
      el.classList.remove('tap-feedback');
    }
  });

  // Decorative glow buttons: keep hover effects but block clicks
  document.querySelectorAll('.glow-btn').forEach((btn) => {
    btn.setAttribute('aria-disabled', 'true');
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
    });
  });

  /* ----------------------
     Class-specific file lists
     ---------------------- */
  async function fetchClassFiles(cls) {
    try {
      const res = await fetch(`${API_BASE}/api/files?class=${encodeURIComponent(cls)}`);
      if (!res.ok) return [];
      const json = await res.json();
      return json.files || [];
    } catch (err) {
      return [];
    }
  }

  function renderClassFiles(container, files) {
    container.innerHTML = '';
    if (!files.length) {
      container.innerHTML = '<li>No files yet.</li>';
      return;
    }
    const visibleFiles = files.slice(0, 4);

    visibleFiles.forEach(f => {
      const li = document.createElement('li');
      li.className = 'class-file-item';
      const a = document.createElement('a');
      a.href = f.url;
      a.textContent = f.name;
      a.title = f.name;
      a.target = '_blank';
      a.rel = 'noopener';
      li.appendChild(a);
      const actions = document.createElement('div');
      actions.className = 'class-file-actions';
      const btn = document.createElement('button');
      btn.className = 'quote-btn class-file-action-btn';
      btn.textContent = 'Preview';
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        previewClassFile(f);
      });
      const download = document.createElement('a');
      download.href = f.url;
      download.className = 'quote-btn class-file-action-btn';
      download.textContent = 'Download';
      download.setAttribute('download', f.name || '');
      actions.appendChild(download);
      actions.appendChild(btn);
      li.appendChild(actions);
      container.appendChild(li);
    });

  }

  const classFileLists = Array.from(document.querySelectorAll('[data-class-files-list]'));
  const classFilesEl = document.getElementById('class-files');
  const classPreviewEl = document.getElementById('class-preview');
  const classPreviewClear = document.getElementById('clear-class-preview');

  function clearClassPreview(message = 'Select a file to preview.') {
    if (!classPreviewEl) return;
    classPreviewEl.innerHTML = `<div class="preview-empty">${message}</div>`;
    if (classPreviewClear) classPreviewClear.style.display = 'none';
  }

  async function previewClassFile(file) {
    if (!classPreviewEl) return;
    if (classPreviewClear) classPreviewClear.style.display = 'inline-flex';
    classPreviewEl.innerHTML = '<div class="preview-loading">Loading preview...</div>';

    const url = `${API_BASE}${file.url.replace('/uploads/', '/preview/')}`;
    const ext = (file.name.split('.').pop() || '').toLowerCase();

    try {
      if (ext === 'pdf') {
        const obj = document.createElement('object');
        obj.className = 'preview-frame';
        obj.type = 'application/pdf';
        obj.data = url;
        obj.innerHTML = `<p>PDF preview not supported in this browser. <a href="${url}" target="_blank" rel="noopener">Open PDF</a></p>`;
        classPreviewEl.innerHTML = '';
        classPreviewEl.appendChild(obj);
        return;
      }

      if (ext === 'docx' || ext === 'doc') {
        if (!window.mammoth) {
          classPreviewEl.innerHTML = '<div class="preview-error">DOCX preview not available.</div>';
          return;
        }
        const resp = await fetch(url);
        if (!resp.ok) throw new Error('fetch');
        const buffer = await resp.arrayBuffer();
        const result = await window.mammoth.convertToHtml({ arrayBuffer: buffer });
        const wrapper = document.createElement('div');
        wrapper.className = 'docx-preview';
        wrapper.innerHTML = result.value || '<p>(Empty document)</p>';
        classPreviewEl.innerHTML = '';
        classPreviewEl.appendChild(wrapper);
        return;
      }

      classPreviewEl.innerHTML = '<div class="preview-error">Preview not supported for this file type.</div>';
    } catch (err) {
      classPreviewEl.innerHTML = '<div class="preview-error">Failed to load preview.</div>';
    }
  }

  if (classPreviewClear) {
    classPreviewClear.addEventListener('click', () => clearClassPreview());
  }
  if (classFileLists.length || classFilesEl) {
    const refreshBtn = document.getElementById('refresh-class-files');
    const targets = classFileLists.length ? classFileLists : [classFilesEl];
    const classFromTargets = (() => {
      const first = targets.find(Boolean);
      const category = first?.dataset?.category || first?.dataset?.class || '';
      return (category.split('_')[0] || category || '').trim();
    })();

    const getLocalSubjectNames = (cls) => {
      try {
        const raw = JSON.parse(localStorage.getItem('subject_names_overrides') || '{}') || {};
        return (raw && raw[cls]) || {};
      } catch (err) {
        return {};
      }
    };

    const loadSubjectTitles = async () => {
      if (!classFromTargets || !classFileLists.length) return;
      const localNames = getLocalSubjectNames(classFromTargets);
      let remoteNames = {};
      try {
        const res = await fetch(`${API_BASE}/api/subjects?class=${encodeURIComponent(classFromTargets)}`);
        const json = await res.json().catch(() => ({}));
        remoteNames = (json && json.subjects) || {};
      } catch (err) {}
      const names = { ...remoteNames, ...localNames };
      classFileLists.forEach((listEl) => {
        const category = listEl.dataset.category || '';
        const subjectKey = (category.split('_')[1] || '').trim();
        if (!subjectKey) return;
        const title = listEl.closest('.subject-box')?.querySelector('.subject-title');
        if (title && names[subjectKey]) title.textContent = names[subjectKey];
      });
    };

    const load = async () => {
      await loadSubjectTitles();
      await Promise.all(
        targets.map(async (listEl) => {
          if (!listEl) return;
          const cls = listEl.dataset.category || listEl.dataset.class;
          if (!cls) return;
          const files = await fetchClassFiles(cls);
          renderClassFiles(listEl, files);
          const metaId = listEl.dataset.metaTarget;
          const metaEl = metaId ? document.getElementById(metaId) : null;
          if (metaEl) {
            metaEl.textContent = `${files.length}/4 files`;
          }
        })
      );
    };
    if (refreshBtn) refreshBtn.addEventListener('click', load);
    window.addEventListener('pageshow', (e) => {
      if (e.persisted) load();
    });
    load();
  }

  } catch (err) {
    console.error('Page init failed:', err);
    document.body.classList.add('page-loaded');
    document.body.classList.remove('mobile-nav-open');
    document.body.style.position = '';
    document.body.style.top = '';
    document.body.style.left = '';
    document.body.style.right = '';
    document.body.style.width = '';
  }
});
