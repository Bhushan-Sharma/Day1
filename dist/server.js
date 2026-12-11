"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const app_1 = require("./app");
const env_1 = require("./config/env");
const database_1 = require("./config/database");
const models_1 = require("./models");
const seed_1 = require("./seeds/seed");
async function bootstrap() {
    try {
        await (0, database_1.connectDatabase)();
        await (0, models_1.syncDatabase)();
        await (0, seed_1.seedIfEmpty)();
        const app = (0, app_1.createApp)();
        app.listen(env_1.env.PORT, () => {
            console.log(`Clinic AI Booking Backend running on http://localhost:${env_1.env.PORT}`);
            console.log(`Configured AI model: ${env_1.env.OPENAI_MODEL}`);
        });
    }
    catch (error) {
        console.error('Failed to start server:', error);
        process.exit(1);
    }
}
bootstrap();
//# sourceMappingURL=server.js.map