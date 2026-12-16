function wavRecording(samples, sampleRate) {
    const headerSize = 44;
    const view = new DataView(new ArrayBuffer(headerSize + samples.length * 2));
    const writeTag = (offset, tag) => {
        for (let index = 0; index < tag.length; index += 1) {
            view.setUint8(offset + index, tag.charCodeAt(index));
        }
    };
    writeTag(0, 'RIFF');
    view.setUint32(4, view.byteLength - 8, true);
    writeTag(8, 'WAVE');
    writeTag(12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true); // PCM
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeTag(36, 'data');
    view.setUint32(40, samples.length * 2, true);
    samples.forEach((value, index) => view.setInt16(headerSize + index * 2, value, true));
    return new Blob([view], {type: 'audio/wav'});
}

function enableVoiceInput(form) {
    const button = form.querySelector('.recommendation-voice');
    const submit = form.querySelector('[type=submit]');
    const description = form.querySelector('textarea');
    const status = form.querySelector('.voice-status');
    const meter = form.querySelector('.voice-recording');
    const timer = meter.querySelector('.voice-time');
    const canvas = meter.querySelector('canvas');
    const cancel = meter.querySelector('.voice-cancel');
    const rate = Number(form.dataset.voiceRate);
    const seconds = Number(form.dataset.voiceSeconds);

    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia ||
        !window.AudioContext || !window.AudioWorkletNode) {
        status.textContent = 'Для записи голоса откройте приложение на localhost или по HTTPS.';
        return;
    }

    let recorder;
    let stream;
    let context;
    let timeout;
    let meterInterval;
    let active = false;

    function releaseMicrophone() {
        clearTimeout(timeout);
        clearInterval(meterInterval);
        if (stream) stream.getTracks().forEach(track => track.stop());
        if (context && context.state !== 'closed') context.close().catch(() => {});
        stream = context = recorder = undefined;
    }

    function showMeter(source) {
        const analyser = context.createAnalyser();
        analyser.fftSize = 1024;
        source.connect(analyser);
        const samples = new Float32Array(analyser.fftSize);
        const levels = new Float32Array(64);
        const brush = canvas.getContext('2d');
        const startedAt = performance.now();
        timer.textContent = '00:00';
        meter.hidden = false;
        description.hidden = true;
        button.classList.add('is-recording');
        button.setAttribute('aria-label', 'Остановить запись');
        button.title = 'Остановить запись';

        function draw() {
            const elapsed = Math.min(seconds, Math.floor((performance.now() - startedAt) / 1000));
            const clock = '00:' + String(elapsed).padStart(2, '0');
            if (clock !== timer.textContent) timer.textContent = clock;
            if (!brush) return;

            analyser.getFloatTimeDomainData(samples);
            let meanSquare = 0;
            for (const sample of samples) meanSquare += sample * sample;
            levels.copyWithin(0, 1);
            levels[levels.length - 1] = Math.sqrt(meanSquare / samples.length);
            brush.clearRect(0, 0, canvas.width, canvas.height);
            brush.fillStyle = '#b84256';
            const step = canvas.width / levels.length;
            for (let index = 0; index < levels.length; index += 1) {
                const height = Math.min(canvas.height, 3 + Math.pow(levels[index], 0.62) * 92);
                brush.fillRect(index * step, (canvas.height - height) / 2, step * 0.62, height);
            }
        }
        draw();
        meterInterval = setInterval(draw, 65);
    }

    function hideMeter() {
        meter.hidden = true;
        description.hidden = false;
        button.classList.remove('is-recording');
        button.setAttribute('aria-label', 'Записать голос');
        button.title = 'Записать голос';
    }

    function resetControls() {
        active = false;
        submit.disabled = false;
        description.readOnly = false;
        button.disabled = false;
        hideMeter();
    }

    async function recognize(event) {
        releaseMicrophone();
        hideMeter();
        button.disabled = true;
        status.textContent = 'Распознаём запись…';
        try {
            const response = await fetch(form.dataset.transcriptionUrl, {
                method: 'POST',
                body: wavRecording(event.data, rate),
                signal: AbortSignal.timeout(60000),
            });
            if (response.redirected) throw new Error('Войдите в приложение снова и повторите запись.');
            const data = await response.json();
            if (!response.ok) throw new Error(data.error);
            description.value = [description.value.trim(), data.text].filter(Boolean).join('\n')
                .slice(0, description.maxLength);
            resetControls();
            status.textContent = '';
            form.dataset.voiceDraft = 'true';
            form.requestSubmit();
        } catch (error) {
            status.textContent = error.name === 'Error' && error.message ?
                error.message : 'Распознать запись не удалось. Попробуйте ещё раз или введите текст.';
            resetControls();
        }
    }

    function stopRecording() {
        if (!recorder) return;
        button.disabled = true;
        recorder.port.postMessage('stop');
        timeout = setTimeout(() => {
            releaseMicrophone();
            resetControls();
            status.textContent = 'Запись прервалась. Попробуйте ещё раз или введите текст.';
        }, 4000);
    }

    cancel.addEventListener('click', () => {
        if (!recorder) return;
        recorder.port.onmessage = null;
        releaseMicrophone();
        resetControls();
        status.textContent = 'Запись отменена.';
        button.focus();
    });

    button.addEventListener('click', async () => {
        if (active) {
            stopRecording();
            return;
        }
        active = true;
        button.disabled = true;
        submit.disabled = true;
        description.readOnly = true;
        status.textContent = 'Запрашиваем доступ к микрофону…';
        try {
            context = new AudioContext({sampleRate: rate});
            stream = await navigator.mediaDevices.getUserMedia({audio: true});
            await context.audioWorklet.addModule(form.dataset.workletUrl);
            recorder = new AudioWorkletNode(context, 'document-voice-recorder', {
                channelCount: 1,
                channelCountMode: 'explicit',
                processorOptions: {maxFrames: seconds * rate},
            });
            recorder.port.onmessage = recognize;
            const source = context.createMediaStreamSource(stream);
            source.connect(recorder).connect(context.destination);
            await context.resume();
            button.disabled = false;
            showMeter(source);
            status.textContent = `Идёт запись. Лимит — ${seconds} секунд.`;
        } catch (error) {
            releaseMicrophone();
            resetControls();
            status.textContent = error.name === 'NotAllowedError' ?
                'Разрешите доступ к микрофону в браузере или введите текст.' :
                'Не удалось включить микрофон. Проверьте устройство или введите текст.';
        }
    });

    window.addEventListener('pagehide', releaseMicrophone);
    button.hidden = false;
}

enableVoiceInput(document.querySelector('.recommendation-form'));
