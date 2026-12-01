window.ChatFiles = (() => {
    const byId = id => document.getElementById(id);
    const dialog = byId('chatFilesDialog');
    if (!dialog) return;
    const input = byId('chatFilesInput'), select = byId('chatFilesSelect'), status = byId('chatFilesStatus');
    const reviewPanel = byId('chatFilesPreview'), warnings = byId('chatFilesWarnings');
    let scope = null, reviewed = null, pending = null, canImport = false;

    function clearReview() {
        reviewed = null;
        reviewPanel.hidden = true;
        byId('chatFilesPreviewSummary').textContent = '';
        warnings.replaceChildren();
    }

    function reset() {
        pending?.abort();
        pending = scope = null;
        input.value = '';
        select.replaceChildren();
        status.textContent = '';
        clearReview();
    }

    const owner = AlteraPage.component('chat-files', {
        stop() { pending?.abort(); return true; },
        clear() { reset(); if (dialog.open) dialog.close(); return true; },
    });

    function sync() {
        const busy = Boolean(pending);
        select.disabled = busy || !select.value;
        input.disabled = busy;
        byId('chatFilesReview').disabled = busy || !input.files.length;
        byId('chatFilesConfirm').disabled = busy || !reviewed;
        byId('chatFilesOpen').disabled = busy || !select.value || Number(select.value) === scope?.session_id;
        byId('chatFilesExport').disabled = busy || !scope?.session_id;
    }

    async function work(task) {
        if (pending || !scope) return;
        const context = scope;
        const controller = new AbortController();
        pending = controller;
        sync();
        const check = () => {
            owner.assert();
            if (scope !== context || !sameCompanion(context) || controller.signal.aborted) {
                throw new Error('The open conversation changed. Reopen Chats to continue.');
            }
        };
        try {
            check();
            await task(async (url, options = {}, as = 'json') => {
                const response = await fetch(url, {...options, cache: 'no-store', signal: controller.signal});
                if (!response.ok) {
                    const error = await response.json().catch(() => ({}));
                    throw new Error(error.error || `The request failed (HTTP ${response.status}).`);
                }
                const payload = await response[as]();
                check();
                return payload;
            });
        } catch (error) {
            if (scope === context && owner.active && !controller.signal.aborted) status.textContent = error.message;
        } finally {
            if (pending === controller) { pending = null; sync(); }
        }
    }

    async function loadChats(request, selected) {
        const chats = await request(`/api/sessions?include_archived=true&avatar_id=${encodeURIComponent(scope.avatar_id)}`);
        const choices = chats.map(chat => {
            const option = document.createElement('option');
            option.value = chat.id;
            option.textContent = `${chat.name || 'Conversation'}${chat.archived ? ' (archived)' : ''}${chat.id === scope.session_id ? ' (current)' : ''}`;
            return option;
        });
        select.replaceChildren(...choices);
        if (chats.some(chat => chat.id === selected)) select.value = selected;
    }

    function form(file) {
        const body = new FormData();
        body.set('avatar_id', scope.avatar_id);
        body.set('file', file);
        return body;
    }

    async function open() {
        if (dialog.open) return;
        // Opened from the phone menu: close the menu so the dialog is not left over it.
        if (byId('sidebar')?.classList.contains('mobile-open') && typeof toggleSidebar === 'function') toggleSidebar();
        reset();
        scope = companionContext();
        canImport = Boolean(scope.avatar_id) && Companion.active?.kids !== true;
        byId('chatFilesLabel').textContent = `Saved conversations with ${scope.avatar_name}`;
        byId('chatFilesDestination').textContent = canImport
            ? `Import into a new conversation with ${scope.avatar_name}.`
            : 'Open a saved companion outside Kids mode to import a chat.';
        byId('chatFilesImport').hidden = !canImport;
        dialog.showModal();
        await work(request => loadChats(request, scope.session_id));
    }

    async function review() {
        const file = input.files[0];
        if (!canImport || !file) return;
        clearReview();
        status.textContent = '';
        if (file.size > 8 * 1024 * 1024) { status.textContent = 'Chat files can be up to 8 MiB.'; sync(); return; }
        await work(async request => {
            status.textContent = 'Reading chat file…';
            const data = await request('/api/sessions/import-jsonl/preview', {method: 'POST', body: form(file)});
            reviewed = {file, token: data.review};
            const count = `${data.message_count} message${data.message_count === 1 ? '' : 's'}`;
            byId('chatFilesPreviewSummary').textContent = `${data.name} · ${count} · ${data.user_name || 'User'} and ${data.character_name || 'Character'} → ${data.companion}`;
            warnings.replaceChildren(...data.warnings.map(message => {
                const item = document.createElement('li');
                item.textContent = message;
                return item;
            }));
            warnings.hidden = data.warnings.length === 0;
            reviewPanel.hidden = false;
            status.textContent = 'Review the speakers and import details.';
        });
    }

    async function confirmImport() {
        if (!reviewed || reviewed.file !== input.files[0]) return;
        await work(async request => {
            const body = form(reviewed.file);
            body.set('review', reviewed.token);
            status.textContent = 'Importing chat…';
            const data = await request('/api/sessions/import-jsonl', {method: 'POST', body});
            clearReview();
            input.value = '';
            await loadChats(request, data.session_id);
            status.textContent = data.created ? 'Chat imported. Choose Open chat to read it.'
                : 'This file was already imported for this companion. Choose Open chat to read it.';
        });
    }

    async function openSelected() {
        const session = Number(select.value);
        const context = scope;
        if (!Number.isSafeInteger(session) || session < 1 || !context || !sameCompanion(context)) return;
        if (isStreaming || isRecording || recordingStarting || voiceTranscribing) {
            status.textContent = 'Finish the current recording or reply before opening another chat.';
            return;
        }
        if (typeof AlteraSharedScene !== 'undefined' && !AlteraSharedScene.prepareNavigation()) return;
        if (typeof ChatControls !== 'undefined' && !await ChatControls.prepareNavigation()) return;
        owner.assert();
        if (scope === context && sameCompanion(context)) window.location.assign(`/?chat=${session}`);
    }

    async function exportCurrent() {
        if (!scope?.session_id) return;
        await work(async request => {
            const id = scope.session_id;
            const blob = await request(`/api/sessions/${id}/export-jsonl`, {}, 'blob');
            MainUI.download(blob, `altera-chat-${id}.jsonl`);
            status.textContent = 'Chat exported.';
        });
    }

    input.addEventListener('change', () => { clearReview(); status.textContent = ''; sync(); });
    select.addEventListener('change', sync);
    dialog.addEventListener('close', () => { if (!dialog.open) reset(); });
    const track = action => () => owner.run(action).catch(error => { if (owner.active) status.textContent = error.message; });
    byId('chatFilesClose').addEventListener('click', () => dialog.close());
    byId('chatFilesReview').addEventListener('click', track(review));
    byId('chatFilesConfirm').addEventListener('click', track(confirmImport));
    byId('chatFilesOpen').addEventListener('click', track(openSelected));
    byId('chatFilesExport').addEventListener('click', track(exportCurrent));
    return Object.freeze({open: track(open)});
})();
