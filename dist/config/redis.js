"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.cacheStore = void 0;
const ioredis_1 = __importDefault(require("ioredis"));
const env_1 = require("./env");
class InMemoryCacheStore {
    store = new Map();
    async get(key) {
        const entry = this.store.get(key);
        if (!entry)
            return null;
        if (entry.expiresAt && Date.now() > entry.expiresAt) {
            this.store.delete(key);
            return null;
        }
        return entry.value;
    }
    async set(key, value, ttlSeconds) {
        const expiresAt = ttlSeconds ? Date.now() + ttlSeconds * 1000 : undefined;
        this.store.set(key, { value, expiresAt });
    }
    async del(key) {
        this.store.delete(key);
    }
    isRedisEnabled() {
        return false;
    }
}
class RedisCacheStore {
    client;
    constructor(url) {
        this.client = new ioredis_1.default(url, {
            maxRetriesPerRequest: 2,
            lazyConnect: true,
        });
        this.client.on('error', (err) => {
            console.warn('[Redis] Connection warning:', err.message);
        });
    }
    async get(key) {
        return this.client.get(key);
    }
    async set(key, value, ttlSeconds) {
        if (ttlSeconds) {
            await this.client.set(key, value, 'EX', ttlSeconds);
        }
        else {
            await this.client.set(key, value);
        }
    }
    async del(key) {
        await this.client.del(key);
    }
    isRedisEnabled() {
        return true;
    }
}
exports.cacheStore = env_1.env.REDIS_URL
    ? new RedisCacheStore(env_1.env.REDIS_URL)
    : new InMemoryCacheStore();
//# sourceMappingURL=redis.js.map