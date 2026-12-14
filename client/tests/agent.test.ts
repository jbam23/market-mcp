// Unit tests for the agent loop. No network and no API key: the model is a
// scripted fake that returns canned responses in order, and the MCP server is
// a fake that returns canned tool output.

import { describe, expect, it } from "vitest";
import type Anthropic from "@anthropic-ai/sdk";
import { runMarketAgent, type ModelClient } from "../src/agent.js";
import type { MarketToolServer, ToolCallOutcome } from "../src/mcpConnection.js";

type FakeResponse = Pick<Anthropic.Message, "content" | "stop_reason" | "usage">;

function toolUse(id: string, name: string, input: unknown): Anthropic.ContentBlock {
  return { type: "tool_use", id, name, input } as Anthropic.ContentBlock;
}

function modelTurn(...content: Anthropic.ContentBlock[]): FakeResponse {
  return {
    content,
    stop_reason: "tool_use",
    usage: { input_tokens: 100, output_tokens: 20 } as Anthropic.Usage,
  };
}

function scriptedModel(responses: FakeResponse[]) {
  const requestsSeen: Anthropic.MessageCreateParamsNonStreaming[] = [];
  const modelClient: ModelClient = {
    async createMessage(request) {
      requestsSeen.push(structuredClone(request));
      const next = responses.shift();
      if (!next) throw new Error("fake model ran out of scripted responses");
      return next;
    },
  };
  return { modelClient, requestsSeen };
}

function fakeToolServer(outcomesByTool: Record<string, ToolCallOutcome | Error>) {
  const callsSeen: Array<{ toolName: string; toolArguments: Record<string, unknown> }> = [];
  const toolServer: MarketToolServer = {
    async listTools() {
      return [
        {
          name: "get_order_book",
          description: "Live order book",
          inputSchema: { type: "object", properties: { symbol: { type: "string" } } },
        },
      ];
    },
    async callTool(toolName, toolArguments) {
      callsSeen.push({ toolName, toolArguments });
      const outcome = outcomesByTool[toolName];
      if (outcome instanceof Error) throw outcome;
      return outcome ?? { text: "no fake output", isError: true };
    },
    async close() {},
  };
  return { toolServer, callsSeen };
}

const orderBookOutput: ToolCallOutcome = {
  text: '{"symbol":"BTC-USD","best_bid":"64250.10","best_ask":"64250.12","spread":"0.02"}',
  isError: false,
};

const validAnswer = {
  symbol: "BTC-USD",
  summary: "The BTC-USD spread is 0.02 USD.",
  figures: [{ label: "spread", value: "0.02", unit: "USD" }],
  toolsUsed: ["get_order_book"],
  confidence: "high",
};

const options = { model: "test-model" };

describe("runMarketAgent", () => {
  it("calls the MCP tool, then returns the validated answer", async () => {
    const { modelClient, requestsSeen } = scriptedModel([
      modelTurn(toolUse("call_1", "get_order_book", { symbol: "BTC-USD" })),
      modelTurn(toolUse("call_2", "submit_answer", validAnswer)),
    ]);
    const { toolServer, callsSeen } = fakeToolServer({ get_order_book: orderBookOutput });

    const result = await runMarketAgent("Spread on BTC-USD?", modelClient, toolServer, options);

    expect(result.ok).toBe(true);
    if (result.ok) expect(result.answer.figures[0].value).toBe("0.02");
    expect(callsSeen).toEqual([{ toolName: "get_order_book", toolArguments: { symbol: "BTC-USD" } }]);
    expect(result.metrics.toolCalls).toEqual(["get_order_book"]);

    // The model saw both the MCP tool and the submit_answer tool.
    const toolNamesOffered = requestsSeen[0].tools!.map((tool) => (tool as Anthropic.Tool).name);
    expect(toolNamesOffered).toEqual(["get_order_book", "submit_answer"]);

    // The tool output went back to the model in the second request.
    const secondRequestLastMessage = requestsSeen[1].messages.at(-1)!;
    expect(JSON.stringify(secondRequestLastMessage.content)).toContain("64250.12");
  });

  it("adds up tokens and counts model calls", async () => {
    const { modelClient } = scriptedModel([
      modelTurn(toolUse("call_1", "get_order_book", { symbol: "BTC-USD" })),
      modelTurn(toolUse("call_2", "submit_answer", validAnswer)),
    ]);
    const { toolServer } = fakeToolServer({ get_order_book: orderBookOutput });

    const result = await runMarketAgent("Spread?", modelClient, toolServer, options);

    expect(result.metrics.modelCalls).toBe(2);
    expect(result.metrics.inputTokens).toBe(200);
    expect(result.metrics.outputTokens).toBe(40);
    expect(result.metrics.latencyMs).toBeGreaterThanOrEqual(0);
  });

  it("sends validation errors back and accepts a corrected answer", async () => {
    const answerWithBadNumber = { ...validAnswer, figures: [{ label: "spread", value: "about 2 cents" }] };
    const { modelClient, requestsSeen } = scriptedModel([
      modelTurn(toolUse("call_1", "submit_answer", answerWithBadNumber)),
      modelTurn(toolUse("call_2", "submit_answer", validAnswer)),
    ]);
    const { toolServer } = fakeToolServer({});

    const result = await runMarketAgent("Spread?", modelClient, toolServer, options);

    expect(result.ok).toBe(true);
    expect(result.metrics.answerRetries).toBe(1);
    const feedback = JSON.stringify(requestsSeen[1].messages.at(-1)!.content);
    expect(feedback).toContain("figures.0.value");
    expect(feedback).toContain('"is_error":true');
  });

  it("gives up with a reason when the answer stays invalid", async () => {
    const answerMissingSymbol = { ...validAnswer, symbol: "bitcoin" };
    const { modelClient } = scriptedModel([
      modelTurn(toolUse("a", "submit_answer", answerMissingSymbol)),
      modelTurn(toolUse("b", "submit_answer", answerMissingSymbol)),
      modelTurn(toolUse("c", "submit_answer", answerMissingSymbol)),
    ]);
    const { toolServer } = fakeToolServer({});

    const result = await runMarketAgent("Spread?", modelClient, toolServer, options);

    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toContain("symbol");
    expect(result.metrics.answerRetries).toBe(2);
  });

  it("turns a crashing tool into an error result instead of crashing the run", async () => {
    const { modelClient, requestsSeen } = scriptedModel([
      modelTurn(toolUse("call_1", "get_order_book", { symbol: "BTC-USD" })),
      modelTurn(toolUse("call_2", "submit_answer", { ...validAnswer, confidence: "low" })),
    ]);
    const { toolServer } = fakeToolServer({ get_order_book: new Error("server went away") });

    const result = await runMarketAgent("Spread?", modelClient, toolServer, options);

    expect(result.ok).toBe(true);
    const toolResult = JSON.stringify(requestsSeen[1].messages.at(-1)!.content);
    expect(toolResult).toContain("server went away");
    expect(toolResult).toContain('"is_error":true');
  });

  it("nudges the model when it answers in plain text instead of submitting", async () => {
    const plainText = {
      content: [{ type: "text", text: "The spread is tiny." } as Anthropic.ContentBlock],
      stop_reason: "end_turn",
      usage: { input_tokens: 50, output_tokens: 10 } as Anthropic.Usage,
    } satisfies FakeResponse;
    const { modelClient } = scriptedModel([plainText, modelTurn(toolUse("a", "submit_answer", validAnswer))]);
    const { toolServer } = fakeToolServer({});

    const result = await runMarketAgent("Spread?", modelClient, toolServer, options);

    expect(result.ok).toBe(true);
    expect(result.metrics.answerRetries).toBe(1);
  });

  it("stops after the model-call limit", async () => {
    const endlessToolCalls = Array.from({ length: 10 }, (_, index) =>
      modelTurn(toolUse(`call_${index}`, "get_order_book", { symbol: "BTC-USD" })),
    );
    const { modelClient } = scriptedModel(endlessToolCalls);
    const { toolServer } = fakeToolServer({ get_order_book: orderBookOutput });

    const result = await runMarketAgent("Spread?", modelClient, toolServer, {
      ...options,
      maxModelCalls: 3,
    });

    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toContain("3 model calls");
    expect(result.metrics.modelCalls).toBe(3);
  });
});
