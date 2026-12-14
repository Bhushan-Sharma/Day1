  import { createApp } from './app';
import { env } from './config/env';
import { connectDatabase } from './config/database';
import { syncDatabase } from './models';
import { seedIfEmpty } from './seeds/seed';

async function bootstrap() {
  try {
    await connectDatabase();
    await syncDatabase();
    await seedIfEmpty();

    const app = createApp();
    app.listen(env.PORT, () => {
      console.log(`Clinic AI Booking Backend running on http://localhost:${env.PORT}`);
      console.log(`Configured AI model: ${env.OPENAI_MODEL}`);
    });
  } catch (error) {
    console.error('Failed to start server:', error);
    process.exit(1);
  }
}

   bootstrap();

