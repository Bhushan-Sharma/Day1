"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ToolRegistry = void 0;
const errors_1 = require("../../utils/errors");
class ToolRegistry {
    tools = new Map();
    register(tool) {
        this.tools.set(tool.name, tool);
    }
    getDefinitions() {
        return Array.from(this.tools.values()).map((tool) => ({
            type: 'function',
            name: tool.name,
            description: tool.description,
            parameters: tool.parameters,
            strict: false,
        }));
    }
    has(name) {
        return this.tools.has(name);
    }
    async execute(name, rawArguments, context) {
        const tool = this.tools.get(name);
        if (!tool) {
            context.sideEffects.toolsExecuted.push({ name, success: false });
            return JSON.stringify({
                success: false,
                error: `Unknown tool "${name}"`,
            });
        }
        let parsedJson;
        try {
            parsedJson = rawArguments ? JSON.parse(rawArguments) : {};
        }
        catch {
            context.sideEffects.toolsExecuted.push({ name, success: false });
            return JSON.stringify({
                success: false,
                error: 'Invalid JSON arguments provided to tool.',
            });
        }
        const validation = tool.schema.safeParse(parsedJson);
        if (!validation.success) {
            context.sideEffects.toolsExecuted.push({ name, success: false });
            return JSON.stringify({
                success: false,
                error: 'Invalid tool arguments.',
                details: validation.error.flatten().fieldErrors,
            });
        }
        try {
            const result = await tool.execute(validation.data, context);
            context.sideEffects.toolsExecuted.push({ name, success: true });
            return JSON.stringify({ success: true, data: result });
        }
        catch (error) {
            context.sideEffects.toolsExecuted.push({ name, success: false });
            if (error instanceof errors_1.AppError) {
                return JSON.stringify({
                    success: false,
                    code: error.code,
                    error: error.message,
                });
            }
            console.error(`[ToolRegistry] Unexpected error in tool "${name}":`, error);
            return JSON.stringify({
                success: false,
                error: 'An error occurred while executing this operation. Please try again.',
            });
        }
    }
}
exports.ToolRegistry = ToolRegistry;
//# sourceMappingURL=ToolRegistry.js.map