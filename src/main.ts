import { provideHttpClient, withFetch } from '@angular/common/http';
import { bootstrapApplication } from '@angular/platform-browser';
import { ChatComponent } from './app/components/chat/chat.component';

bootstrapApplication(ChatComponent, {
  providers: [provideHttpClient(withFetch())],
}).catch(console.error);
