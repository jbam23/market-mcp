// Ask a market question from the command line:
//   npm run ask -- "What is the spread on BTC-USD right now?"

import "dotenv/config";
import Anthropic from "@anthropic-ai/sdk";
import { anthropicModelClient, runMarketAgent } from "./agent.js";
import { connectToMarketServer } from "./mcpConnection.js";

const question = process.argv.slice(2).join(" ").trim();
if (!question) {
  console.error('Usage: npm run ask -- "What is the spread on BTC-USD?"');
  process.exit(1);
}
if (!process.env.ANTHROPIC_API_KEY) {
  console.error("Set ANTHROPIC_API_KEY in client/.env first.");
  process.exit(1);
}

const toolServer = await connectToMarketServer();
try {
  const result = await runMarketAgent(question, anthropicModelClient(new Anthropic()), toolServer, {
    model: process.env.MARKET_AGENT_MODEL ?? "claude-sonnet-5-5",
  });

  if (result.ok) {
    console.log(JSON.stringify(result.answer, null, 2));
  } else {
    console.error(`No valid answer: ${result.reason}`);
    process.exitCode = 1;
  }
  const { latencyMs, modelCalls, toolCalls, inputTokens, outputTokens, answerRetries } =
    result.metrics;
  console.log(
    `\n${latencyMs} ms | ${modelCalls} model calls | tools: ${toolCalls.join(", ") || "none"} | ` +
      `${inputTokens} input + ${outputTokens} output tokens | ${answerRetries} retries`,
  );
} finally {
  await toolServer.close();
}
