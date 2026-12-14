// Starts the Python market-mcp server as a child process and talks to it over
// stdio, the same way Claude Desktop does. The agent only sees the small
// MarketToolServer interface below, so tests can swap in a fake server.

import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import path from "node:path";
import { fileURLToPath } from "node:url";

export interface ToolDefinition {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
}

export interface ToolCallOutcome {
  text: string; // what we hand back to the model
  isError: boolean;
}

export interface MarketToolServer {
  listTools(): Promise<ToolDefinition[]>;
  callTool(toolName: string, toolArguments: Record<string, unknown>): Promise<ToolCallOutcome>;
  close(): Promise<void>;
}

const thisFolder = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(thisFolder, "..", "..");

export async function connectToMarketServer(): Promise<MarketToolServer> {
  // Point MARKET_MCP_PYTHON at your venv's python, e.g. .venv/bin/python
  // (on Windows: .venv\Scripts\python.exe).
  // A relative path is resolved from where you run npm (the client folder).
  const configuredPython = process.env.MARKET_MCP_PYTHON ?? "python";
  const pythonCommand = /[\\/]/.test(configuredPython)
    ? path.resolve(process.cwd(), configuredPython)
    : configuredPython;

  const transport = new StdioClientTransport({
    command: pythonCommand,
    args: ["-m", "market_mcp.server"],
    cwd: repoRoot,
    stderr: "pipe", // keep server logs out of the CLI output
  });
  const mcpClient = new Client({ name: "market-mcp-agent", version: "1.0.0" });
  await mcpClient.connect(transport);

  return {
    async listTools() {
      const response = await mcpClient.listTools();
      return response.tools.map((tool) => ({
        name: tool.name,
        description: tool.description ?? "",
        inputSchema: tool.inputSchema as Record<string, unknown>,
      }));
    },

    async callTool(toolName, toolArguments) {
      const result = await mcpClient.callTool({ name: toolName, arguments: toolArguments });
      const contentBlocks = (result.content ?? []) as Array<{ type: string; text?: string }>;
      const text = contentBlocks
        .filter((block) => block.type === "text" && block.text !== undefined)
        .map((block) => block.text)
        .join("\n");
      // market-mcp reports bad input as {"error": "..."} instead of throwing,
      // so treat that as an error too.
      const returnedErrorObject = /^\s*\{\s*"error"\s*:/.test(text);
      return { text, isError: Boolean(result.isError) || returnedErrorObject };
    },

    async close() {
      await mcpClient.close();
    },
  };
}
