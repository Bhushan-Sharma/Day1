// Decoupled voice interaction service using Browser Web Speech API.
// Structured as a clean adapter interface so it can later be upgraded to OpenAI Realtime API
// without changing the AI orchestration or conversation state.

interface BrowserSpeechRecognitionEvent {
  results: ArrayLike<{
    isFinal: boolean;
    0: { transcript: string };
  }>;
}

interface BrowserSpeechRecognitionErrorEvent {
  error: string;
}

interface BrowserSpeechRecognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((event: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((event: BrowserSpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

type SpeechRecognitionConstructor = new () => BrowserSpeechRecognition;

function getSpeechRecognitionConstructor(): SpeechRecognitionConstructor | null {
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return win.SpeechRecognition || win.webkitSpeechRecognition || null;
}

export const voiceService = {
  isRecognitionSupported(): boolean {
    return typeof window !== 'undefined' && getSpeechRecognitionConstructor() !== null;
  },

  isSynthesisSupported(): boolean {
    return typeof window !== 'undefined' && 'speechSynthesis' in window;
  },

  createRecognition(callbacks: {
    lang?: string;
    onStart?: () => void;
    onInterim?: (transcript: string) => void;
    onFinal: (transcript: string) => void;
    onError: (message: string) => void;
    onEnd?: () => void;
  }): { start: () => void; stop: () => void } | null {
    const RecognitionCtor = getSpeechRecognitionConstructor();
    if (!RecognitionCtor) return null;

    const recognition = new RecognitionCtor();
    recognition.lang = callbacks.lang || 'en-US';
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;

    let finalTranscript = '';

    recognition.onstart = () => {
      callbacks.onStart?.();
    };

    recognition.onresult = (event) => {
      let interim = '';
      for (let i = 0; i < event.results.length; i++) {
        const res = event.results[i];
        if (res.isFinal) {
          finalTranscript += res[0].transcript + ' ';
        } else {
          interim += res[0].transcript;
        }
      }

      const combined = (finalTranscript + interim).trim();
      if (interim && combined) {
        callbacks.onInterim?.(combined);
      }
      if (finalTranscript.trim()) {
        const text = finalTranscript.trim();
        finalTranscript = '';
        callbacks.onFinal(text);
      }
    };

    recognition.onerror = (event) => {
      if (event.error === 'aborted' || event.error === 'no-speech') {
        callbacks.onError(
          event.error === 'no-speech'
            ? 'No speech detected. Please try speaking again or type your message.'
            : 'Voice input stopped.'
        );
      } else if (event.error === 'not-allowed') {
        callbacks.onError(
          'Microphone permission denied. Please allow microphone access or use text input.'
        );
      } else {
        callbacks.onError(`Voice recognition error (${event.error}). You can use text input anytime.`);
      }
    };

    recognition.onend = () => {
      callbacks.onEnd?.();
    };

    return {
      start: () => recognition.start(),
      stop: () => recognition.stop(),
    };
  },

  speak(
    text: string,
    callbacks?: {
      onStart?: () => void;
      onEnd?: () => void;
      onError?: () => void;
    }
  ): void {
    if (!this.isSynthesisSupported() || !text.trim()) {
      callbacks?.onEnd?.();
      return;
    }

    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.02;
    utterance.pitch = 1.0;

    utterance.onstart = () => callbacks?.onStart?.();
    utterance.onend = () => callbacks?.onEnd?.();
    utterance.onerror = () => callbacks?.onError?.();

    window.speechSynthesis.speak(utterance);
  },

  stopSpeaking(): void {
    if (this.isSynthesisSupported()) {
      window.speechSynthesis.cancel();
    }
  },
};

