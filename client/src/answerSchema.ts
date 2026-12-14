// The typed contract between the model and our code.
// The model must hand back its final answer in this shape (by calling the
// submit_answer tool). We validate it with zod before anything else uses it,
// so probabilistic model output never leaks into the app unchecked.

import { z } from "zod";

export const MarketFigureSchema = z.object({
  label: z.string().min(1).describe("What the number is, like 'spread' or 'VWAP'"),
  value: z
    .string()
    .regex(/^-?\d+(\.\d+)?$/, "value must be a plain decimal number as a string")
    .describe("The number as a decimal string, copied from tool output, like '64250.12'"),
  unit: z.string().optional().describe("Unit if any, like 'USD' or '%'"),
});

export const MarketAnswerSchema = z.object({
  symbol: z
    .string()
    .regex(/^[A-Z0-9]+-[A-Z0-9]+$/, "symbol must look like BTC-USD")
    .describe("The trading pair the answer is about, like BTC-USD"),
  summary: z.string().min(1).describe("One or two plain sentences answering the question"),
  figures: z.array(MarketFigureSchema).describe("The key numbers behind the answer"),
  toolsUsed: z.array(z.string()).describe("Names of the market-mcp tools that were called"),
  confidence: z
    .enum(["high", "medium", "low"])
    .describe("low if a tool returned an error or the data was missing"),
});

export type MarketAnswer = z.infer<typeof MarketAnswerSchema>;

// JSON Schema version of the same contract, sent to the model as the
// submit_answer tool's input_schema.
export function marketAnswerJsonSchema(): Record<string, unknown> {
  const jsonSchema = z.toJSONSchema(MarketAnswerSchema) as Record<string, unknown>;
  delete jsonSchema["$schema"]; // the API wants a plain object schema
  return jsonSchema;
}

// Turns a zod error into a short message the model can act on when it retries.
export function describeValidationProblems(error: z.ZodError): string {
  return error.issues
    .map((issue) => `${issue.path.join(".") || "(root)"}: ${issue.message}`)
    .join("; ");
}
