(() => {
    const element = name => document.getElementById('updates' + name);
    const dialog = element('Dialog');
    if (!dialog) return;

    let timer;
    let generation = 0;
    let confirmUndo = false;
    let current;

    function render(state) {
        current = state;
        const {release, previous, phase, managed} = state;
        const busy = ['checking', 'downloading', 'restarting'].includes(phase);
        const size = release?.size;
        const instructions = [];
        if (state.notice) instructions.push(state.notice);
        if (release && size) instructions.push(`Version ${release.version} · about ${Math.ceil(size / 1e6)} MB`);
        if (release && (!managed || !size)) instructions.push('Open the releases page to see available downloads.');
        if (confirmUndo && previous) {
            instructions.push(`Return to version ${previous}? Your conversations, settings and backups stay where they are.`);
        }
        element('Status').textContent = state.message || `You have version ${state.current}.`;
        element('Details').textContent = instructions.join(' ');
        element('Check').disabled = busy;
        element('Download').hidden = busy || phase === 'downloaded' || !managed || !size;
        element('Install').hidden = phase !== 'downloaded';
        element('Stop').hidden = phase !== 'downloading';
        element('Undo').hidden = busy || !previous || confirmUndo;
        element('ConfirmUndo').hidden = busy || !previous || !confirmUndo;
        const progress = element('Progress');
        progress.hidden = phase !== 'downloading';
        if (size) {
            progress.max = size;
            progress.value = state.received;
        }
        const releases = element('Releases');
        releases.href = state.page;
        releases.hidden = !release;
        if (phase === 'checking' || phase === 'downloading') timer = setTimeout(refresh, 800);
    }

    async function refresh(action) {
        clearTimeout(timer);
        const requested = ++generation;
        try {
            const options = action ? {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({action})
            } : {cache: 'no-store'};
            const response = await fetch('/api/updates', options);
            const state = await response.json();
            if (!dialog.open || generation !== requested) return;
            if (!response.ok) throw new Error(state.error || 'Altera could not complete the update action.');
            render(state);
            return state;
        } catch (error) {
            if (dialog.open && generation === requested) {
                if (current) render(current);
                element('Status').textContent = error.message || 'Altera could not complete the update action.';
                element('Check').disabled = false;
            }
        }
    }

    // What the last check found, on the page: a line in Settings and a dot on the buttons that open it.
    function announce(state) {
        const news = element('News');
        news.hidden = !state.newer;
        news.textContent = state.newer ? `Altera ${state.newer} is out. Choose Check for updates to get it.` : '';
        document.querySelectorAll('[data-settings-toggle]').forEach(button => {
            button.querySelector('.update-dot')?.remove();
            if (!state.newer) return;
            const dot = document.createElement('span');
            dot.className = 'update-dot';
            dot.setAttribute('role', 'img');
            dot.setAttribute('aria-label', 'An update is out');
            button.append(dot);
        });
        element('DailyRow').hidden = element('DailyHint').hidden = false;
        element('Daily').checked = state.daily;
    }

    // Asks Altera, not GitHub. Altera itself looks once a day, only when that is turned on (core/updates.py).
    async function look(again = 10) {
        try {
            const response = await fetch('/api/updates', {cache: 'no-store'});
            if (!response.ok) return;                      // from a phone, or in the kids view
            const state = await response.json();
            announce(state);
            if (state.phase === 'checking' && again > 0) setTimeout(() => look(again - 1), 3000);
        } catch { /* Altera is closing or restarting */ }
    }
    look();
    setInterval(look, 6 * 3600 * 1000);

    element('Daily').addEventListener('change', async () => {
        const toggle = element('Daily'), wanted = toggle.checked;
        toggle.disabled = true;
        try {
            const response = await fetch('/api/updates', {method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({action: 'daily', on: wanted})});
            if (!response.ok) throw new Error();
            await look();
        } catch {
            toggle.checked = !wanted;
            element('News').hidden = false;
            element('News').textContent = 'That could not be saved. Try again.';
        } finally { toggle.disabled = false; }
    });

    element('Open').addEventListener('click', async () => {
        dialog.showModal();
        element('Status').textContent = 'Checking GitHub for a newer version…';
        element('Check').disabled = true;
        const state = await refresh();
        if (dialog.open && state?.phase === 'idle') refresh('check');
    });
    element('Check').addEventListener('click', () => refresh('check'));
    element('Download').addEventListener('click', () => refresh('download'));
    element('Stop').addEventListener('click', () => refresh('stop'));
    element('Install').addEventListener('click', () => refresh('install'));
    element('Undo').addEventListener('click', () => {
        confirmUndo = true;
        render(current);
        element('ConfirmUndo').focus();
    });
    element('ConfirmUndo').addEventListener('click', () => refresh('undo'));
    dialog.addEventListener('close', () => {
        clearTimeout(timer);
        generation++;
        confirmUndo = false;
        look();
    });
})();
