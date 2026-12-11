"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.agentOrchestrator = exports.AgentOrchestrator = void 0;
class AgentOrchestrator {
    async run(params) {
        const maxIterations = params.maxIterations ?? 8;
        const tools = params.toolRegistry.getDefinitions();
        const input = [
            ...params.history.map((m) => ({
                role: m.role,
                content: m.content,
            })),
            {
                role: 'user',
                content: params.userMessage,
            },
        ];
        for (let step = 0; step < maxIterations; step++) {
            const response = await params.provider.createResponse({
                model: params.model,
                instructions: params.instructions,
                input,
                tools,
            });
            if (response.functionCalls.length === 0) {
                return {
                    reply: response.outputText ||
                        'I am sorry, I could not generate a response. Could you please rephrase your request?',
                    sideEffects: params.context.sideEffects,
                };
            }
            // Append model output items (including function_call items) to input
            input.push(...response.rawOutputItems);
            // Execute each requested function call and append function_call_output
            for (const call of response.functionCalls) {
                const output = await params.toolRegistry.execute(call.name, call.arguments, params.context);
                input.push({
                    type: 'function_call_output',
                    call_id: call.call_id,
                    output,
                });
            }
        }
        return {
            reply: 'I ran into too many steps while checking your request. Please let me know what specific clinic, date, or appointment detail you would like to continue with.',
            sideEffects: params.context.sideEffects,
        };
    }
}
exports.AgentOrchestrator = AgentOrchestrator;
exports.agentOrchestrator = new AgentOrchestrator();
//# sourceMappingURL=AgentOrchestrator.js.map