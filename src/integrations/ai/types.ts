export interface LLMToolDefinition {
  type: 'function';
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  strict: boolean;
}

export interface LLMFunctionCall {
  type: 'function_call';
  id?: string;
  call_id: string;
  name: string;
  arguments: string;
}

export interface LLMFunctionCallOutput {
  type: 'function_call_output';
  call_id: string;
  output: string;
}

export interface LLMChatMessage {
  role: 'user' | 'assistant' | 'system' | 'developer';
  content: string;
}

export type LLMInputItem = LLMChatMessage | LLMFunctionCall | LLMFunctionCallOutput;

export interface LLMResponse {
  id: string;
  outputText: string;
  functionCalls: LLMFunctionCall[];
  rawOutputItems: LLMInputItem[];
}

export interface LLMProvider {
  readonly name: string;
  isConfigured(): boolean;
  createResponse(params: {
    model?: string;
    instructions: string;
    input: LLMInputItem[];
    tools: LLMToolDefinition[];
  }): Promise<LLMResponse>;
}

