class DocumentVoiceRecorder extends AudioWorkletProcessor {
    constructor(options) {
        super();
        this.samples = new Int16Array(options.processorOptions.maxFrames);
        this.length = 0;
        this.finished = false;
        this.port.onmessage = () => this.finish();
    }

    finish() {
        if (this.finished) return;
        this.finished = true;
        const samples = this.samples.subarray(0, this.length);
        this.port.postMessage(samples, [samples.buffer]);
    }

    process(inputs) {
        if (this.finished) return false;
        const channel = inputs[0][0];
        if (!channel) return true;

        const count = Math.min(channel.length, this.samples.length - this.length);
        for (let index = 0; index < count; index += 1) {
            const level = Math.max(-1, Math.min(1, channel[index]));
            this.samples[this.length++] = level * (level < 0 ? 32768 : 32767);
        }
        if (this.length === this.samples.length) this.finish();
        return !this.finished;
    }
}

registerProcessor('document-voice-recorder', DocumentVoiceRecorder);
