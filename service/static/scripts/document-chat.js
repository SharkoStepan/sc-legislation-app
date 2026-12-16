function enableDocumentChat(chat) {
    const form = chat.querySelector('form');
    const input = form.elements.description;
    const topic = form.elements.topic;
    const send = form.querySelector('[type=submit]');
    const voice = form.querySelector('.recommendation-voice');
    const voiceStatus = form.querySelector('.voice-status');
    const history = chat.querySelector('.chat-history');
    const reset = chat.querySelector('.chat-reset');
    const status = chat.querySelector('.chat-error');
    const progress = chat.querySelector('.chat-progress');

    function scrollToLatest() {
        history.scrollTop = history.scrollHeight;
    }

    function addMessage(role) {
        const element = document.createElement('div');
        element.classList.add('chat-message', role);
        history.append(element);
        return element;
    }

    function updateBusy(busy) {
        input.readOnly = busy;
        reset.disabled = busy;
        send.disabled = busy;
        if (voice) voice.disabled = busy;
        history.setAttribute('aria-busy', String(busy));
        if (progress) progress.textContent = busy ? 'Подбираю документ…' : '';
    }

    form.addEventListener('submit', async event => {
        event.preventDefault();
        const draft = input.value.trim();
        if (!draft || input.readOnly) return;

        const voiceInput = form.dataset.voiceDraft === 'true';
        delete form.dataset.voiceDraft;
        const priorTopic = topic.value;
        const fields = new FormData(form);
        fields.set('description', draft);
        status.textContent = '';
        if (voice) voiceStatus.textContent = '';
        const outgoing = addMessage('chat-user');
        outgoing.textContent = draft;
        input.value = '';
        updateBusy(true);
        scrollToLatest();

        try {
            const response = await fetch(form.action, {
                method: 'POST',
                headers: {Accept: 'application/json'},
                body: fields,
            });
            if (response.redirected) throw new Error('Войдите в приложение снова, чтобы продолжить чат.');
            const result = await response.json();
            if (!response.ok) throw new Error(result.error);

            const answer = document.createElement('template');
            answer.innerHTML = result.answer;
            history.querySelectorAll('.chat-assistant:not(.chat-welcome) [data-reply]')
                .forEach(option => { option.disabled = true; });
            history.querySelector('.chat-edit-voice')?.remove();
            const reply = addMessage('chat-assistant');
            reply.append(answer.content);
            if (voiceInput) {
                const edit = document.createElement('button');
                edit.type = 'button';
                edit.className = 'chat-edit-voice';
                edit.textContent = 'Исправить распознанный текст';
                edit.addEventListener('click', () => {
                    if (input.readOnly) return;
                    outgoing.remove();
                    reply.remove();
                    topic.value = priorTopic;
                    input.value = draft;
                    reset.hidden = !history.querySelector('.chat-user');
                    history.querySelectorAll('.chat-assistant:last-child [data-reply]')
                        .forEach(option => { option.disabled = false; });
                    input.focus();
                    scrollToLatest();
                });
                outgoing.append(edit);
            }
            topic.value = result.topic;
            reset.hidden = false;
        } catch (error) {
            outgoing.remove();
            input.value = draft;
            status.textContent = error.name === 'Error' && error.message ?
                error.message : 'Не удалось получить ответ. Отправьте сообщение ещё раз.';
        } finally {
            updateBusy(false);
            scrollToLatest();
            if (window.matchMedia('(pointer: fine)').matches) input.focus({preventScroll: true});
        }
    });

    input.addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && !input.readOnly) {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    history.addEventListener('click', event => {
        const reply = event.target.closest('[data-reply]');
        if (!reply || input.readOnly) return;
        input.value = reply.dataset.reply;
        // A welcome example begins a new topic, even after several messages.
        if (reply.closest('.chat-welcome')) topic.value = '';
        form.requestSubmit();
    });

    reset.addEventListener('click', () => {
        if (input.readOnly) return;
        history.querySelectorAll('.chat-message:not(.chat-welcome)').forEach(message => message.remove());
        topic.value = '';
        input.value = '';
        status.textContent = '';
        if (voice) voiceStatus.textContent = '';
        reset.hidden = true;
        input.focus();
        scrollToLatest();
    });

    chat.classList.add('is-interactive');
    reset.hidden = !history.querySelector('.chat-user');
    scrollToLatest();
}

enableDocumentChat(document.querySelector('.contracts-chat'));
