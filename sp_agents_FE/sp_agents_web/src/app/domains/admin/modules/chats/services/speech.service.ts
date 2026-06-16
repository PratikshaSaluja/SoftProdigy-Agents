import { Injectable, signal } from '@angular/core';
import { Observable } from 'rxjs';

/** User-facing copy for SpeechRecognitionErrorEvent.error codes */
const SPEECH_ERROR_MESSAGES: Record<string, string> = {
  'not-allowed':
    'Microphone access was blocked. Allow the microphone for this site in your browser settings.',
  'no-speech': 'No speech was detected. Try again and speak clearly.',
  aborted: '',
  network: 'Voice recognition failed due to a network issue.',
  'audio-capture': 'No microphone was found or it could not be opened.',
  'service-not-allowed': 'Speech recognition is disabled or unavailable in this browser.',
  'bad-grammar': 'Could not process that speech. Try simpler phrases.',
};

@Injectable({ providedIn: 'root' })
export class SpeechService {
  readonly isSupported =
    typeof window !== 'undefined' &&
    ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window);

  readonly isListening = signal(false);

  /** Partial transcript while the user is still speaking (interim results). */
  readonly interimTranscript = signal('');

  /** Last error to show near the mic; cleared when starting a new session. */
  readonly lastError = signal<string | null>(null);

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  private recognition: any = null;

  /**
   * Start listening. Emits the final transcribed text (may be empty) and completes,
   * or errors if recognition fails before a normal end.
   */
  listen(): Observable<string> {
    return new Observable<string>((observer) => {
      if (this.isListening()) {
        observer.error(new Error('Voice input is already active'));
        return;
      }

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const Ctor = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;
      if (!Ctor) {
        observer.error(new Error('Speech recognition is not supported in this browser'));
        return;
      }

      this.lastError.set(null);
      this.interimTranscript.set('');
      let accumulatedFinal = '';
      let sessionDone = false;

      const resetUi = () => {
        this.isListening.set(false);
        this.interimTranscript.set('');
        this.recognition = null;
      };

      const finish = (text: string) => {
        if (sessionDone) return;
        sessionDone = true;
        resetUi();
        const t = text.trim();
        if (t) {
          observer.next(t);
        }
        observer.complete();
      };

      const fail = (message: string) => {
        if (sessionDone) return;
        sessionDone = true;
        resetUi();
        observer.error(new Error(message));
      };

      this.recognition = new Ctor();
      this.recognition.lang =
        typeof navigator !== 'undefined' && navigator.language
          ? navigator.language
          : 'en-US';
      this.recognition.interimResults = true;
      this.recognition.continuous = false;
      this.recognition.maxAlternatives = 1;

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      this.recognition.onresult = (event: any) => {
        let interim = '';
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const result = event.results[i];
          const piece = result[0]?.transcript ?? '';
          if (result.isFinal) {
            const p = piece.trim();
            if (p) {
              accumulatedFinal += (accumulatedFinal ? ' ' : '') + p;
            }
          } else {
            interim += piece;
          }
        }
        this.interimTranscript.set(interim.trim());
      };

      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      this.recognition.onerror = (event: any) => {
        const code = String(event.error ?? '');
        const friendly = SPEECH_ERROR_MESSAGES[code];
        if (friendly) {
          this.lastError.set(friendly);
        } else if (code && code !== 'aborted') {
          this.lastError.set('Voice input stopped unexpectedly.');
        }

        if (code === 'aborted') {
          const combined = [accumulatedFinal, this.interimTranscript()]
            .filter((s) => s.trim().length > 0)
            .join(' ')
            .trim();
          this.interimTranscript.set('');
          finish(combined);
          return;
        }
        fail(friendly || code || 'Speech recognition error');
      };

      this.recognition.onend = () => {
        if (sessionDone) return;
        const tail = this.interimTranscript();
        this.interimTranscript.set('');
        const combined = [accumulatedFinal, tail].filter((s) => s.trim().length > 0).join(' ').trim();
        finish(combined);
      };

      try {
        this.recognition.start();
        this.isListening.set(true);
      } catch {
        this.lastError.set('Could not start the microphone. Try again.');
        fail('Could not start voice input');
        return;
      }

      return () => {
        if (!sessionDone && this.recognition) {
          try {
            this.recognition.abort();
          } catch {
            try {
              this.recognition.stop();
            } catch {
              /* ignore */
            }
          }
        }
      };
    });
  }

  /** End capture gracefully (user pressed stop); final results are delivered via onend. */
  stop(): void {
    if (!this.recognition || !this.isListening()) return;
    try {
      this.recognition.stop();
    } catch {
      try {
        this.recognition.abort();
      } catch {
        /* ignore */
      }
    }
  }

  clearError(): void {
    this.lastError.set(null);
  }
}
