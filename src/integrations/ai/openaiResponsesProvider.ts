import OpenAI from 'openai';
import type {
  FunctionTool,
  ResponseInputItem,
  ResponseFunctionToolCall,
} from 'openai/resources/responses/responses';
import { env } from '../../config/env';
import { AppError } from '../../utils/errors';
import {
  LLMFunctionCall,
  LLMInputItem,
  LLMProvider,
  LLMResponse,
  LLMToolDefinition,
} from './types';

export class OpenAIResponsesProvider implements LLMProvider {
  public readonly name = 'openai-responses';
  private client: OpenAI | null = null;

  private getClient(): OpenAI {
    if (!env.OPENAI_API_KEY) {
      throw new AppError(
        'AI service is not configured. Please set OPENAI_API_KEY in the backend environment.',
        503,
        'AI_NOT_CONFIGURED'
      );
    }
    if (!this.client) {
      this.client = new OpenAI({ apiKey: env.OPENAI_API_KEY });
    }
    return this.client;
  }

  isConfigured(): boolean {
    return Boolean(env.OPENAI_API_KEY && env.OPENAI_API_KEY.trim().length > 0);
  }

  async createResponse(params: {
    model?: string;
    instructions: string;
    input: LLMInputItem[];
    tools: LLMToolDefinition[];
  }): Promise<LLMResponse> {
    const client = this.getClient();
    const model = params.model || env.OPENAI_MODEL;

    const openAiTools: FunctionTool[] = params.tools.map((t) => ({
      type: 'function',
      name: t.name,
      description: t.description,
      parameters: t.parameters,
      strict: t.strict,
    }));

    const openAiInput: ResponseInputItem[] = params.input.map((item) => {
      if ('role' in item) {
        return {
          role: item.role,
          content: item.content,
        };
      }
      if (item.type === 'function_call') {
        const fc: ResponseFunctionToolCall = {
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

      const functionCalls: LLMFunctionCall[] = [];
      const rawOutputItems: LLMInputItem[] = [];

      for (const item of response.output) {
        if (item.type === 'function_call') {
          const call: LLMFunctionCall = {
            type: 'function_call',
            id: item.id,
            call_id: item.call_id,
            name: item.name,
            arguments: item.arguments,
          };
          functionCalls.push(call);
          rawOutputItems.push(call);
        } else if (item.type === 'message') {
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
    } catch (error) {
      if (error instanceof AppError) throw error;
      const errObj = error as { status?: number; message?: string; code?: string };
      console.error('[OpenAIResponsesProvider] API Error:', errObj?.message || error);

      if (errObj?.status === 401) {
        throw new AppError(
          'AI service authentication failed. Please verify the server OpenAI API key.',
          502,
          'AI_AUTH_ERROR'
        );
      }
      if (errObj?.status === 429) {
        throw new AppError(
          'The AI assistant is currently experiencing high demand. Please try again in a few moments.',
          503,
          'AI_RATE_LIMIT'
        );
      }
      throw new AppError(
        'The AI assistant is temporarily unavailable. Please try again shortly or use the calendar and booking controls directly.',
        503,
        'AI_UNAVAILABLE'
      );
    }
  }
}

export const openAIResponsesProvider = new OpenAIResponsesProvider();

