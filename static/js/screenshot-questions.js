/* One screenshot in memory, scoped to the conversation that opened the dialog. */
const ScreenshotQuestions = (() => {
    'use strict';
    const el = name => document.getElementById('screenshot' + name);
    const limit = 8 * 1024 * 1024, pixels = 4 * 1024 * 1024, side = 4096;
    const captureApi = () => navigator.mediaDevices?.getDisplayMedia;
    let view = null;

    function scope() {
        if (!Number.isSafeInteger(currentSessionId) || currentSessionId <= 0 ||
                !AlteraAPI.epoch || Companion.active?.kids) return null;
        return {session_id: currentSessionId, avatar_id: Companion.active?.id || '', dataset_epoch: AlteraAPI.epoch};
    }

    const same = (a, b) => a && b && a.session_id === b.session_id && a.avatar_id === b.avatar_id && a.dataset_epoch === b.dataset_epoch;
    const current = item => view === item && el('Dialog').open && same(item.origin, scope());
    const status = text => { el('Status').textContent = text; };
    const stopTracks = stream => stream?.getTracks().forEach(track => track.stop());

    function contextChanged() {
        const button = el('Open');
        if (!button) return;
        button.hidden = Companion.active?.kids === true;
        if (view && !same(view.origin, scope())) close();
    }

    function render(item) {
        const ocr = el('Mode').value === 'ocr';
        const busy = !!item.task;
        const recipient = item.model ? item.model.model + ' at ' + item.model.origin + '.' : '';
        el('Destination').textContent = [
            ocr ? (item.ocrEngine ? 'Extracts text on the Altera host with ' + item.ocrEngine + '.' : 'Local OCR is unavailable.') : '',
            recipient ? (ocr ? 'The reviewed text and question go to ' : 'The screenshot and question go to ') + recipient
                : (item.reviewReady ? 'Choose a chat model in Settings to send a question.' : 'Checking the configured model…'),
        ].filter(Boolean).join(' ');
        el('OcrPanel').hidden = !ocr;
        el('TextPanel').hidden = !item.extracted;
        el('File').disabled = el('Capture').disabled = el('Mode').disabled = busy;
        el('Question').disabled = el('Text').disabled = item.task?.kind === 'send';
        el('Read').disabled = busy || !item.blob || !item.ocrEngine;
        el('Send').disabled = busy || !item.model || !item.blob || !el('Question').value.trim()
            || (ocr && (!item.extracted || !el('Text').value.trim()));
        el('Send').textContent = ocr ? 'Send reviewed text and question' : 'Send screenshot and question';
        el('Close').textContent = item.task?.submitted ? 'Close' : 'Discard';
    }

    function removeImage(item) {
        if (item.url) URL.revokeObjectURL(item.url);
        item.url = item.blob = null;
        item.extracted = false;
        item.attempt = null;
        el('Text').value = '';
        el('Preview').removeAttribute('src');
        el('Preview').hidden = true;
    }

    function close() {
        const item = view;
        if (!item) return;
        view = null;
        item.review.abort();
        item.task?.controller.abort();
        stopTracks(item.stream);
        item.stream = null;
        removeImage(item);
        for (const field of ['File', 'Question']) el(field).value = '';
        status('');
        if (el('Dialog').open) el('Dialog').close();
    }

    async function request(url, data, signal) {
        const init = data ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)} : {};
        const response = await fetch(url, {...init, signal, cache: 'no-store'});
        const result = await response.json().catch(() => null);
        if (!response.ok || !result) throw new Error(result?.error || 'The screenshot request could not be completed.');
        return result;
    }

    async function review(item) {
        try {
            const data = await request('/api/screenshots/context', item.origin, item.review.signal);
            if (!current(item)) return;
            item.model = data.destination;
            item.ocrEngine = data.ocr_engine;
            item.reviewReady = true;
            if (!item.model && item.ocrEngine) el('Mode').value = 'ocr';
            render(item);
        } catch (error) {
            if (current(item)) status(error.message);
        }
    }

    function open() {
        if (view) return view;
        const origin = scope();
        if (!origin) return null;
        const item = {origin, review: new AbortController()};
        view = item;
        el('Context').textContent = 'For ' + (Companion.active?.name || 'this conversation');
        el('Mode').value = 'vision';
        el('Capture').hidden = !captureApi();
        el('Dialog').showModal();
        render(item);
        void review(item);
        return item;
    }

    async function task(item, kind, work) {
        if (!current(item) || item.task) return;
        const job = {kind, controller: new AbortController()};
        item.task = job;
        const yours = () => current(item) && item.task === job && !job.controller.signal.aborted;
        render(item);
        try { await work(job, yours); }
        catch (error) { if (yours()) status(error.message || 'Could not prepare this screenshot.'); }
        finally {
            if (yours()) { item.task = null; render(item); }
        }
    }

    async function png(source, width, height, resize = false) {
        if (!width || !height || (!resize && (width > side || height > side || width * height > pixels))) {
            throw new Error('Choose a screenshot within 4 megapixels and 4096 pixels per side.');
        }
        const scale = Math.min(1, side / width, side / height, Math.sqrt(pixels / (width * height)));
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.floor(width * scale));
        canvas.height = Math.max(1, Math.floor(height * scale));
        try {
            const ctx = canvas.getContext('2d', {alpha: false});
            if (!ctx) throw new Error('This browser could not prepare the screenshot.');
            ctx.fillStyle = '#fff';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
            const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
            if (!blob || blob.size > limit) throw new Error('The prepared screenshot must be no larger than 8 MiB.');
            return blob;
        } finally {
            canvas.width = canvas.height = 1;
        }
    }

    function preview(item, blob) {
        item.blob = blob;
        item.url = URL.createObjectURL(blob);
        el('Preview').src = item.url;
        el('Preview').hidden = false;
        status('');
    }

    function choose(item, file) {
        return task(item, 'preview', async (_job, yours) => {
            removeImage(item);
            if (!file || !['image/png', 'image/jpeg'].includes(file.type) || !file.size || file.size > limit) {
                throw new Error('Choose one PNG or JPEG no larger than 8 MiB.');
            }
            status('Preparing a screenshot preview…');
            const image = await createImageBitmap(file);
            try {
                if (!yours()) return;
                const blob = await png(image, image.width, image.height);
                if (yours()) preview(item, blob);
            } finally { image.close(); }
        });
    }

    function capture(item) {
        return task(item, 'capture', async (_job, yours) => {
            removeImage(item);
            el('File').value = '';
            status('Choose a window or screen in the browser picker.');
            const stream = await navigator.mediaDevices.getDisplayMedia({video: true, audio: false});
            if (!yours()) { stopTracks(stream); return; }
            item.stream = stream;
            const video = document.createElement('video');
            video.muted = true;
            video.playsInline = true;
            video.srcObject = stream;
            let timeout;
            let frame;
            try {
                await Promise.race([video.play(), new Promise((_resolve, reject) => {
                    timeout = setTimeout(() => reject(new Error('The shared surface did not provide a frame.')), 5000);
                })]);
                // Drawing happens synchronously before png() waits for encoding, so release the capture now.
                if (yours()) frame = png(video, video.videoWidth, video.videoHeight, true);
            } finally {
                clearTimeout(timeout);
                stopTracks(item.stream);
                item.stream = null;
                video.srcObject = null;
            }
            if (frame) {
                const blob = await frame;
                if (yours()) preview(item, blob);
            }
        });
    }

    function encode(blob, signal) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            const abort = () => reader.abort();
            signal.addEventListener('abort', abort, {once: true});
            reader.onloadend = () => {
                signal.removeEventListener('abort', abort);
                const prefix = 'data:image/png;base64,';
                if (typeof reader.result === 'string' && reader.result.startsWith(prefix)) resolve(reader.result.slice(prefix.length));
                else reject(new Error('The screenshot could not be read.'));
            };
            reader.readAsDataURL(blob);
        });
    }

    function extract(item) {
        return task(item, 'ocr', async (job, yours) => {
            item.extracted = false;
            status('Reading the image locally…');
            render(item);
            const image = await encode(item.blob, job.controller.signal);
            if (!yours()) return;
            const result = await request('/api/screenshots/ocr', {...item.origin, image_png: image}, job.controller.signal);
            if (!yours()) return;
            if (typeof result.text !== 'string') throw new Error('The OCR response could not be read.');
            item.extracted = true;
            el('Text').value = result.text;
            status(result.truncated ? 'The extracted text was shortened to 6,000 characters. Review it before sending.'
                : result.text ? 'Review the extracted text before sending.' : 'No text was found. You can type it into the review box.');
        });
    }

    function send(item) {
        if (isStreaming || isRecording || recordingStarting || voiceTranscribing || pendingForSession()) {
            status('Finish the current recording or reply before sending a screenshot question.');
            return;
        }
        return task(item, 'send', async (job, yours) => {
            const mode = el('Mode').value;
            const question = el('Question').value.trim();
            const text = el('Text').value.trim();
            const target = item.model?.review;
            if (!item.blob || !target || !question || (mode === 'ocr' && (!item.extracted || !text))) return;
            const identity = JSON.stringify([mode, question, mode === 'ocr' ? text : '', target]);
            if (item.attempt?.identity !== identity) item.attempt = {identity, id: 'shot_' + crypto.randomUUID().replace(/-/g, '')};
            const id = item.attempt.id;
            const extra = mode === 'ocr' ? {text} : {image_png: await encode(item.blob, job.controller.signal)};
            if (!yours()) return;
            job.submitted = true;
            status('Waiting for the model. You can close this window while it replies in this conversation.');
            render(item);
            const signal = job.controller.signal;
            const sent = await request('/api/screenshots/ask', {...item.origin, mode, question, review: target, request_id: id, ...extra}, signal);
            if (!yours()) return;
            if (sent.request_id !== id || sent.session_id !== item.origin.session_id) throw new Error('The screenshot reply could not be verified.');
            const deadline = Date.now() + 110000;
            while (yours() && Date.now() < deadline) {
                const result = await request('/api/chat/requests/' + encodeURIComponent(id), null, signal);
                if (!yours()) return;
                if (result.request_id !== id || result.session_id !== item.origin.session_id) throw new Error('The screenshot reply belongs to a different conversation.');
                if (result.status === 'saved') {
                    close();
                    await loadMessages(item.origin.session_id);
                    return;
                }
                if (['failed', 'interrupted'].includes(result.status)) {
                    item.attempt = null;
                    throw new Error(result.error || 'The screenshot question could not be answered.');
                }
                await new Promise(resolve => setTimeout(resolve, 400));
            }
            if (yours()) status('The model is still processing. Check this conversation or retry the same request.');
        });
    }

    function paste(event) {
        const images = [...(event.clipboardData?.items || [])].filter(item => item.kind === 'file' && item.type.startsWith('image/'));
        if (!images.length) return;
        const item = open();
        if (!item) return;
        event.preventDefault();
        if (images.length !== 1) { status('Paste one screenshot at a time.'); return; }
        el('File').value = '';
        void choose(item, images[0].getAsFile());
    }

    AlteraPage.ready(() => {
        el('Open').addEventListener('click', open);
        el('File').addEventListener('change', event => { if (view) void choose(view, event.target.files[0]); });
        el('Capture').addEventListener('click', () => { if (view) void capture(view); });
        el('Mode').addEventListener('change', () => { if (view) { status(''); render(view); } });
        for (const field of ['Question', 'Text']) el(field).addEventListener('input', () => { if (view) render(view); });
        el('Read').addEventListener('click', () => { if (view) void extract(view); });
        el('Send').addEventListener('click', () => { if (view) void send(view); });
        el('Close').addEventListener('click', close);
        el('Dialog').addEventListener('cancel', event => { event.preventDefault(); close(); });
        el('Dialog').addEventListener('close', () => { if (!el('Dialog').open) close(); });
        el('Dialog').addEventListener('paste', paste);
        document.getElementById('messageInput').addEventListener('paste', paste);
        window.addEventListener('pagehide', close);
        contextChanged();
    });
    return Object.freeze({contextChanged});
})();
