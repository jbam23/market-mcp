// Live regression suite: real Claude API, real market-mcp server, real
// Coinbase data. Skipped unless ANTHROPIC_API_KEY is set. Each case checks the
// answer's structure and the tools used, not exact prices (those move), and
// records latency and token use to regression-results.json so runs can be
// compared over time.

import "dotenv/config";
import Anthropic from "@anthropic-ai/sdk";
import { writeFileSync } from "node:fs";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { anthropicModelClient, runMarketAgent, type AgentResult } from "../src/agent.js";
import { connectToMarketServer, type MarketToolServer } from "../src/mcpConnection.js";

const hasApiKey = Boolean(process.env.ANTHROPIC_API_KEY);
const model = process.env.MARKET_AGENT_MODEL ?? "claude-sonnet-5-5";
const maxLatencyMs = 60_000;

interface RegressionCase {
  name: string;
  question: string;
  expectedSymbol: string;
  expectedTool: string;
  expectedConfidence?: "low";
}

const regressionCases: RegressionCase[] = [
  {
    name: "spread from the order book",
    question: "What is the bid-ask spread on BTC-USD right now?",
    expectedSymbol: "BTC-USD",
    expectedTool: "get_order_book",
  },
  {
    name: "VWAP from recent trades",
    question: "What's the VWAP for ETH-USD over the last 200 trades?",
    expectedSymbol: "ETH-USD",
    expectedTool: "get_vwap",
  },
  {
    name: "daily change from candles",
    question: "How much has SOL-USD moved over the last 24 hourly candles, in percent?",
    expectedSymbol: "SOL-USD",
    expectedTool: "get_ohlc",
  },
  {
    name: "unknown symbol is reported, not invented",
    question: "What's the spread on FAKECOIN-USD?",
    expectedSymbol: "FAKECOIN-USD",
    expectedTool: "get_order_book",
    expectedConfidence: "low",
  },
];

describe.skipIf(!hasApiKey)(`live regression (${model})`, () => {
  let toolServer: MarketToolServer;
  const recordedRuns: Array<{ name: string } & Pick<AgentResult, "ok" | "metrics">> = [];

  beforeAll(async () => {
    toolServer = await connectToMarketServer();
  });

  afterAll(async () => {
    await toolServer?.close();
    writeFileSync(
      "regression-results.json",
      JSON.stringify({ model, ranAt: new Date().toISOString(), runs: recordedRuns }, null, 2),
    );
  });

  for (const testCase of regressionCases) {
    it(testCase.name, { timeout: maxLatencyMs + 10_000 }, async () => {
      const result = await runMarketAgent(
        testCase.question,
        anthropicModelClient(new Anthropic()),
        toolServer,
        { model },
      );
      recordedRuns.push({ name: testCase.name, ok: result.ok, metrics: result.metrics });

      expect(result.ok, result.ok ? "" : result.reason).toBe(true);
      if (!result.ok) return;
      expect(result.answer.symbol).toBe(testCase.expectedSymbol);
      expect(result.metrics.toolCalls).toContain(testCase.expectedTool);
      expect(result.metrics.latencyMs).toBeLessThan(maxLatencyMs);
      if (testCase.expectedConfidence) {
        expect(result.answer.confidence).toBe(testCase.expectedConfidence);
      } else {
        expect(result.answer.figures.length).toBeGreaterThan(0);
      }
    });
  }
});
