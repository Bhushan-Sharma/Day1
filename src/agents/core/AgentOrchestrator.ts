import { LLMInputItem, LLMProvider } from '../../integrations/ai/types';
import { ToolExecutionContext, ToolRegistry } from './ToolRegistry';

export interface OrchestratorRunParams {
  provider: LLMProvider;
  model?: string;
  instructions: string;
  history: Array<{ role: 'user' | 'assistant'; content: string }>;
  userMessage: string;
  toolRegistry: ToolRegistry;
  context: ToolExecutionContext;
  maxIterations?: number;
}

export interface OrchestratorResult {
  reply: string;
  sideEffects: ToolExecutionContext['sideEffects'];
}

export class AgentOrchestrator {
  async run(params: OrchestratorRunParams): Promise<OrchestratorResult> {
    const maxIterations = params.maxIterations ?? 8;
    const tools = params.toolRegistry.getDefinitions();

    const input: LLMInputItem[] = [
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
          reply:
            response.outputText ||
            'I am sorry, I could not generate a response. Could you please rephrase your request?',
          sideEffects: params.context.sideEffects,
        };
      }

      // Append model output items (including function_call items) to input
      input.push(...response.rawOutputItems);

      // Execute each requested function call and append function_call_output
      for (const call of response.functionCalls) {
        const output = await params.toolRegistry.execute(
          call.name,
          call.arguments,
          params.context
        );
        input.push({
          type: 'function_call_output',
          call_id: call.call_id,
          output,
        });
      }
    }

    return {
      reply:
        'I ran into too many steps while checking your request. Please let me know what specific clinic, date, or appointment detail you would like to continue with.',
      sideEffects: params.context.sideEffects,
    };
  }
}

export const agentOrchestrator = new AgentOrchestrator();

