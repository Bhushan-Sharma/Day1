export type ToolArguments = Record<string, unknown>;

export interface AgentTool {
  description: string;
  properties: Record<string, { type: 'string'; description: string }>;
  required: string[];
  status: (args: ToolArguments) => string;
  execute: (args: ToolArguments) => Promise<unknown>;
}

export function input(args: ToolArguments, key: string, optional = false): string {
  const value = args[key];
  if (value === undefined && optional) return '';
  if (typeof value !== 'string' || (!optional && !value.trim())) {
    throw new Error(`${key} must be a ${optional ? 'string' : 'non-empty string'}.`);
  }
  return value.trim();
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'The request failed.';
}
