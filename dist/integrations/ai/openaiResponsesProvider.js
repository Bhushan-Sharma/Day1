"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.openAIResponsesProvider = exports.OpenAIResponsesProvider = void 0;
const openai_1 = __importDefault(require("openai"));
const env_1 = require("../../config/env");
const errors_1 = require("../../utils/errors");
class OpenAIResponsesProvider {
    name = 'openai-responses';
    client = null;
    getClient() {
        if (!env_1.env.OPENAI_API_KEY) {
            throw new errors_1.AppError('AI service is not configured. Please set OPENAI_API_KEY in the backend environment.', 503, 'AI_NOT_CONFIGURED');
        }
        if (!this.client) {
            this.client = new openai_1.default({ apiKey: env_1.env.OPENAI_API_KEY });
        }
        return this.client;
    }
    isConfigured() {
        return Boolean(env_1.env.OPENAI_API_KEY && env_1.env.OPENAI_API_KEY.trim().length > 0);
    }
    async createResponse(params) {
        const client = this.getClient();
        const model = params.model || env_1.env.OPENAI_MODEL;
        const openAiTools = params.tools.map((t) => ({
            type: 'function',
            name: t.name,
            description: t.description,
            parameters: t.parameters,
            strict: t.strict,
        }));
        const openAiInput = params.input.map((item) => {
            if ('role' in item) {
                return {
                    role: item.role,
                    content: item.content,
                };
            }
            if (item.type === 'function_call') {
                const fc = {
                    type: 'function_call',
                    call_id: item.call_id,
                    name: item.name,
                    arguments: item.arguments,
                    ...(item.id ? { id: item.id } : {}),
                };
                return fc;
            }
            return {
                type: 'function_call_output',
                call_id: item.call_id,
                output: item.output,
            };
        });
        try {
            const response = await client.responses.create({
                model,
                instructions: params.instructions,
                input: openAiInput,
                tools: openAiTools,
                tool_choice: 'auto',
            });
            const functionCalls = [];
            const rawOutputItems = [];
            for (const item of response.output) {
                if (item.type === 'function_call') {
                    const call = {
                        type: 'function_call',
                        id: item.id,
                        call_id: item.call_id,
                        name: item.name,
                        arguments: item.arguments,
                    };
                    functionCalls.push(call);
                    rawOutputItems.push(call);
                }
                else if (item.type === 'message') {
                    const textContent = item.content
                        .filter((part) => part.type === 'output_text')
                        .map((part) => ('text' in part ? part.text : ''))
                        .join('\n')
                        .trim();
                    if (textContent) {
                        rawOutputItems.push({ role: 'assistant', content: textContent });
                    }
                }
            }
            return {
                id: response.id,
                outputText: response.output_text?.trim() ?? '',
                functionCalls,
                rawOutputItems,
            };
        }
        catch (error) {
            if (error instanceof errors_1.AppError)
                throw error;
            const errObj = error;
            console.error('[OpenAIResponsesProvider] API Error:', errObj?.message || error);
            if (errObj?.status === 401) {
                throw new errors_1.AppError('AI service authentication failed. Please verify the server OpenAI API key.', 502, 'AI_AUTH_ERROR');
            }
            if (errObj?.status === 429) {
                throw new errors_1.AppError('The AI assistant is currently experiencing high demand. Please try again in a few moments.', 503, 'AI_RATE_LIMIT');
            }
            throw new errors_1.AppError('The AI assistant is temporarily unavailable. Please try again shortly or use the calendar and booking controls directly.', 503, 'AI_UNAVAILABLE');
        }
    }
}
exports.OpenAIResponsesProvider = OpenAIResponsesProvider;
exports.openAIResponsesProvider = new OpenAIResponsesProvider();
//# sourceMappingURL=openaiResponsesProvider.js.map