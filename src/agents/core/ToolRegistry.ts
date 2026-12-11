import { ZodType } from 'zod';
import { LLMToolDefinition } from '../../integrations/ai/types';
import { AppError } from '../../utils/errors';

export interface ToolExecutionContext {
  userId: string;
  userTimezone: string;
  selectedDate?: string;
  sideEffects: {
    calendarUpdated: boolean;
    highlightedDates: string[];
    bookedAppointmentId?: string;
    toolsExecuted: Array<{ name: string; success: boolean }>;
  };
}

export interface RegisteredTool<TArgs = unknown> {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  schema: ZodType<TArgs>;
  execute: (args: TArgs, context: ToolExecutionContext) => Promise<unknown>;
}

export class ToolRegistry {
  private tools = new Map<string, RegisteredTool<any>>();

  register<TArgs>(tool: RegisteredTool<TArgs>): void {
    this.tools.set(tool.name, tool);
  }

  getDefinitions(): LLMToolDefinition[] {
    return Array.from(this.tools.values()).map((tool) => ({
      type: 'function',
      name: tool.name,
      description: tool.description,
      parameters: tool.parameters,
      strict: false,
    }));
  }

  has(name: string): boolean {
    return this.tools.has(name);
  }

  async execute(
    name: string,
    rawArguments: string,
    context: ToolExecutionContext
  ): Promise<string> {
    const tool = this.tools.get(name);
    if (!tool) {
      context.sideEffects.toolsExecuted.push({ name, success: false });
      return JSON.stringify({
        success: false,
        error: `Unknown tool "${name}"`,
      });
    }

    let parsedJson: unknown;
    try {
      parsedJson = rawArguments ? JSON.parse(rawArguments) : {};
    } catch {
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
    } catch (error) {
      context.sideEffects.toolsExecuted.push({ name, success: false });
      if (error instanceof AppError) {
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

