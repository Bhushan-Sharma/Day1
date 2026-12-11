import { ChangeDetectionStrategy, Component, ElementRef, afterRenderEffect, inject, signal, viewChild } from '@angular/core';
import { AgentService } from '../../services/agent.service';

@Component({
  selector: 'app-chat',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './chat.component.html',
})
export class ChatComponent {
  readonly agent = inject(AgentService);
  private readonly transcript = viewChild<ElementRef<HTMLElement>>('transcript');
  readonly draft = signal('');

  constructor() {
    afterRenderEffect(() => {
      this.agent.messages();
      this.agent.busy();
      this.agent.activeToolStatus();
      const panel = this.transcript()?.nativeElement;
      if (panel) panel.scrollTop = panel.scrollHeight;
    });
  }

  send(event: Event) {
    event.preventDefault();
    if (!this.draft().trim() || this.agent.busy()) return;
    void this.agent.send(this.draft());
    this.draft.set('');
  }

  onEnter(event: Event) {
    const key = event as KeyboardEvent;
    if (!key.shiftKey && !key.isComposing) this.send(event);
  }


}
