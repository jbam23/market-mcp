// The agent loop: Claude decides which market-mcp tools to call, we run them
// over MCP, feed the results back, and finish when Claude submits an answer
// that passes the zod schema.

import type Anthropic from "@anthropic-ai/sdk";
import {
  MarketAnswerSchema,
  describeValidationProblems,
  marketAnswerJsonSchema,
  type MarketAnswer,
} from "./answerSchema.js";
import type { MarketToolServer } from "./mcpConnection.js";

const SUBMIT_ANSWER_TOOL = "submit_answer";

const SYSTEM_PROMPT = `You answer questions about crypto markets using the market-mcp tools.
Always get numbers from the tools; never guess prices.
When you are done, call the ${SUBMIT_ANSWER_TOOL} tool exactly once with your final answer.
Copy numbers from tool output as decimal strings. If a tool returned an error, say so in the summary and set confidence to "low".`;

// The only part of the Anthropic SDK the agent needs. Tests pass a fake.
export interface ModelClient {
  createMessage(
    request: Anthropic.MessageCreateParamsNonStreaming,
  ): Promise<Pick<Anthropic.Message, "content" | "stop_reason" | "usage">>;
}

export function anthropicModelClient(anthropic: Anthropic): ModelClient {
  return { createMessage: (request) => anthropic.messages.create(request) };
}

export interface AgentOptions {
  model: string;
  maxModelCalls?: number; // hard stop so a confused model can't loop forever
  maxAnswerRetries?: number; // how many invalid answers we tolerate
  maxTokensPerCall?: number;
}

export interface RunMetrics {
  latencyMs: number;
  modelCalls: number;
  toolCalls: string[]; // market-mcp tool names, in call order
  inputTokens: number;
  outputTokens: number;
  answerRetries: number;
}

export type AgentResult =
  | { ok: true; answer: MarketAnswer; metrics: RunMetrics }
  | { ok: false; reason: string; metrics: RunMetrics };

export async function runMarketAgent(
  question: string,
  modelClient: ModelClient,
  toolServer: MarketToolServer,
  options: AgentOptions,
): Promise<AgentResult> {
  const maxModelCalls = options.maxModelCalls ?? 8;
  const maxAnswerRetries = options.maxAnswerRetries ?? 2;
  const startedAt = Date.now();
  const metrics: RunMetrics = {
    latencyMs: 0,
    modelCalls: 0,
    toolCalls: [],
    inputTokens: 0,
    outputTokens: 0,
    answerRetries: 0,
  };
  type ResultWithoutMetrics =
    | { ok: true; answer: MarketAnswer }
    | { ok: false; reason: string };
  const finish = (result: ResultWithoutMetrics): AgentResult => {
    metrics.latencyMs = Date.now() - startedAt;
    return { ...result, metrics } as AgentResult;
  };

  const marketTools = await toolServer.listTools();
  const marketToolNames = new Set(marketTools.map((tool) => tool.name));
  const toolsForModel: Anthropic.Tool[] = [
    ...marketTools.map((tool) => ({
      name: tool.name,
      description: tool.description,
      input_schema: tool.inputSchema as Anthropic.Tool.InputSchema,
    })),
    {
      name: SUBMIT_ANSWER_TOOL,
      description: "Submit your final answer. Call this once, at the end.",
      input_schema: marketAnswerJsonSchema() as Anthropic.Tool.InputSchema,
    },
  ];

  const conversation: Anthropic.MessageParam[] = [{ role: "user", content: question }];

  while (metrics.modelCalls < maxModelCalls) {
    const response = await modelClient.createMessage({
      model: options.model,
      max_tokens: options.maxTokensPerCall ?? 1024,
      system: SYSTEM_PROMPT,
      tools: toolsForModel,
      messages: conversation,
    });
    metrics.modelCalls += 1;
    metrics.inputTokens += response.usage.input_tokens;
    metrics.outputTokens += response.usage.output_tokens;
    conversation.push({ role: "assistant", content: response.content });

    const toolRequests = response.content.filter(
      (block): block is Anthropic.ToolUseBlock => block.type === "tool_use",
    );

    // The model stopped talking without submitting an answer: nudge it once more.
    if (toolRequests.length === 0) {
      if (metrics.answerRetries >= maxAnswerRetries) {
        return finish({ ok: false, reason: "model never submitted an answer" });
      }
      metrics.answerRetries += 1;
      conversation.push({
        role: "user",
        content: `Please finish by calling ${SUBMIT_ANSWER_TOOL} with your answer.`,
      });
      continue;
    }

    const toolResults: Anthropic.ToolResultBlockParam[] = [];
    for (const request of toolRequests) {
      if (request.name === SUBMIT_ANSWER_TOOL) {
        const validation = MarketAnswerSchema.safeParse(request.input);
        if (validation.success) {
          return finish({ ok: true, answer: validation.data });
        }
        // Invalid answer: tell the model exactly what was wrong and let it retry.
        if (metrics.answerRetries >= maxAnswerRetries) {
          return finish({
            ok: false,
            reason: `answer failed validation: ${describeValidationProblems(validation.error)}`,
          });
        }
        metrics.answerRetries += 1;
        toolResults.push({
          type: "tool_result",
          tool_use_id: request.id,
          is_error: true,
          content: `Your answer did not match the schema. Fix these and call ${SUBMIT_ANSWER_TOOL} again: ${describeValidationProblems(validation.error)}`,
        });
      } else if (marketToolNames.has(request.name)) {
        metrics.toolCalls.push(request.name);
        const outcome = await safelyCallTool(toolServer, request.name, request.input);
        toolResults.push({
          type: "tool_result",
          tool_use_id: request.id,
          is_error: outcome.isError,
          content: outcome.text,
        });
      } else {
        toolResults.push({
          type: "tool_result",
          tool_use_id: request.id,
          is_error: true,
          content: `Unknown tool: ${request.name}`,
        });
      }
    }
    conversation.push({ role: "user", content: toolResults });
  }

  return finish({ ok: false, reason: `stopped after ${maxModelCalls} model calls` });
}

// A tool that throws (server crashed, bad arguments) becomes an error result
// the model can read, instead of crashing the whole run.
async function safelyCallTool(
  toolServer: MarketToolServer,
  toolName: string,
  toolInput: unknown,
): Promise<{ text: string; isError: boolean }> {
  try {
    return await toolServer.callTool(toolName, (toolInput ?? {}) as Record<string, unknown>);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return { text: `Tool ${toolName} failed: ${message}`, isError: true };
  }
}
