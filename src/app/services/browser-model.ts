export interface BrowserModelSession {
  prompt(text: string, options: { responseConstraint: object; signal: AbortSignal }): Promise<string>;
  destroy(): void;
}

interface BrowserModel {
  availability(): Promise<'unavailable' | 'downloadable' | 'downloading' | 'available'>;
  create(options: { monitor: (monitor: EventTarget) => void }): Promise<BrowserModelSession>;
}

export async function openBrowserModel(onStatus: (status: string) => void) {
  const model = (globalThis as typeof globalThis & { LanguageModel?: BrowserModel }).LanguageModel;
  const availability = await model?.availability();
  if (!model || availability === 'unavailable') {
    throw new Error('On-device AI is unavailable here. Open this app in an up-to-date desktop Chrome browser on a supported device.');
  }
  onStatus(availability === 'available' ? 'Starting on-device AI…' : 'Downloading the on-device model…');
  return model.create({
    monitor(target) {
      target.addEventListener('downloadprogress', (event) => {
        const { loaded, total } = event as ProgressEvent;
        if (total > 0) onStatus(`Downloading the on-device model… ${Math.round(100 * loaded / total)}%`);
      });
    },
  });
}
