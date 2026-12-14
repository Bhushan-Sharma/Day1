import { Component, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';

interface Message {
  from: string;
  text: string;
}

@Component({
  selector: 'app-root',
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  private http = inject(HttpClient);

  scenario = 'clinic';
  messages = signal<Message[]>([]);
  busy = signal(false);

  send(box: HTMLInputElement) {
    const text = box.value.trim();
    if (!text) return;

    box.value = '';
    this.add('You', text);
    this.busy.set(true);

    // The .NET API runs the agent loop and returns the agent's final reply.
    this.http
      .post<{ reply: string }>('http://localhost:5080/api/chat', { scenario: this.scenario, message: text })
      .subscribe({
        next: (res) => {
          this.add('Agent', res.reply);
          this.busy.set(false);
        },
        error: () => {
          this.add('Error', 'Could not reach the agent. Is the .NET API running?');
          this.busy.set(false);
        },
      });
  }

  private add(from: string, text: string) {
    this.messages.update((list) => [...list, { from, text }]);
  }
}
