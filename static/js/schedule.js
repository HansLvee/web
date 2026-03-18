(function () {
  const root = document.getElementById('scheduleRoot');
  const daySwitch = document.getElementById('daySwitch');
  if (!root || !daySwitch) return;

  let data;
  try {
    data = JSON.parse(root.getAttribute('data-timetable') || '{}');
  } catch (e) {
    root.innerHTML = '<div class="schedule-loading">Invalid timetable.json</div>';
    return;
  }

  let weekdayMap = {};
  try {
    weekdayMap = JSON.parse(root.getAttribute('data-weekdays') || '{}');
  } catch (e) {
    weekdayMap = {};
  }

  const templates = data.templates || {};
  const courses = data.courses || {};

  const dayKeys = Object.keys(templates)
    .filter(k => /^D\d+$/i.test(k))
    .sort((a, b) => Number(a.slice(1)) - Number(b.slice(1)));

  const defaultDay = guessTodayDayKey(dayKeys) || (dayKeys[0] || 'D01');

  // day switch buttons
  daySwitch.innerHTML = '';
  dayKeys.forEach((dk) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'day-btn';
    btn.dataset.day = dk;

    const num = weekdayMap[dk] || dk;
    btn.innerHTML = `<span>${num}</span>`;
    btn.addEventListener('click', () => renderDay(dk));
    daySwitch.appendChild(btn);
  });

  renderDay(defaultDay);

  function renderDay(dayKey) {
    [...daySwitch.querySelectorAll('.day-btn')].forEach(b => {
      b.classList.toggle('active', b.dataset.day === dayKey);
    });

    const dayTpl = templates[dayKey] || {};

    const rows = [];
    for (let i = 1; i <= 12; i++) rows.push('P' + String(i).padStart(2, '0'));

    // For rowspan: mark covered rows per column
    const covered = {
      name: new Set(),
      location: new Set(),
      teacher: new Set()
    };

    const table = document.createElement('table');
    table.className = 'tt';
    table.innerHTML = `
      <thead>
        <tr>
          <th>Period</th>
          <th class="col-name">Lesson</th>
          <th class="col-loc">Location</th>
          <th class="col-tea">Teacher</th>
        </tr>
      </thead>
      <tbody></tbody>
    `;

    const tbody = table.querySelector('tbody');

    rows.forEach((pKey) => {
      const tr = document.createElement('tr');
      const th = document.createElement('th');
      th.textContent = pKey;
      tr.appendChild(th);

      appendMaybeCell(tr, buildCell(dayTpl, pKey, 'name', covered));
      appendMaybeCell(tr, buildCell(dayTpl, pKey, 'location', covered));
      appendMaybeCell(tr, buildCell(dayTpl, pKey, 'teacher', covered));

      tbody.appendChild(tr);
    });

    root.innerHTML = '';
    root.appendChild(table);
  }

  function appendMaybeCell(tr, node) {
    // If a cell is covered by rowspan, buildCell returns null => do nothing
    if (node) tr.appendChild(node);
  }

  function buildCell(dayTpl, pKey, col, covered) {
    if (covered[col].has(pKey)) return null;

    const td = document.createElement('td');

    const items = Array.isArray(dayTpl[pKey]) ? dayTpl[pKey] : [];
    const first = items[0];

    // Empty cell when no course exists
    if (!first || !first.courseId) {
      td.innerHTML = '';
      return td;
    }

    const span = normalizeSpan(first.span);

    // Apply rowspan for this column cell
    if (span > 1) {
      td.rowSpan = span;

      const start = Number(pKey.slice(1));
      for (let i = 1; i < span; i++) {
        const nextIdx = start + i;
        if (nextIdx > 12) break;
        const nextKey = 'P' + String(nextIdx).padStart(2, '0');
        covered[col].add(nextKey);
      }
    }

    const course = courses[first.courseId] || {};
    const nameText = course.nameText || first.courseId;
    const locationText = course.locationText || '';
    const teacherText = course.teacherText || '';

    if (col === 'name') {
      td.innerHTML = `
        <div class="course">
          <div class="course-title">${escapeHtml(nameText)}</div>
        </div>
      `;
    } else if (col === 'location') {
      td.innerHTML = locationText
        ? `<div class="course"><div class="course-title">${escapeHtml(locationText)}</div></div>`
        : '';
    } else if (col === 'teacher') {
      td.innerHTML = teacherText
        ? `<div class="course"><div class="course-title">${escapeHtml(teacherText)}</div></div>`
        : '';
    }

    return td;
  }

  function normalizeSpan(span) {
    const s = Number(span);
    if (!Number.isFinite(s) || s <= 0) return 2; // default 2
    return Math.min(12, Math.max(1, s));
  }

  function guessTodayDayKey(availableDayKeys) {
    // meta.dayMapping: 1=Monday ... 7=Sunday
    const js = new Date().getDay(); // 0=Sunday...6=Saturday
    const d = (js === 0) ? 7 : js;
    const dk = 'D' + String(d).padStart(2, '0');
    return availableDayKeys.includes(dk) ? dk : null;
  }

  function escapeHtml(s) {
    return String(s)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#039;');
  }
})();