export const SCHEMES = [
  { id: "large-cap", label: "Large Cap", short: "Large Cap", queryName: "HDFC Large Cap Fund Direct Growth" },
  { id: "mid-cap", label: "Mid Cap", short: "Mid Cap", queryName: "HDFC Mid Cap Fund Direct Growth" },
  { id: "small-cap", label: "Small Cap", short: "Small Cap", queryName: "HDFC Small Cap Fund Direct Growth" },
  { id: "multi-cap", label: "Multi Cap", short: "Multi Cap", queryName: "HDFC Multi Cap Fund Direct Growth" },
  { id: "silver-fof", label: "Silver ETF FoF", short: "Silver ETF FoF", queryName: "HDFC Silver ETF FoF Direct Growth" },
] as const;

export const FACTS = [
  { id: "expense_ratio", label: "Expense ratio", prompt: "expense ratio" },
  { id: "exit_load", label: "Exit load", prompt: "exit load" },
  { id: "riskometer", label: "Riskometer", prompt: "riskometer" },
  { id: "min_sip", label: "Min SIP", prompt: "minimum SIP" },
  { id: "benchmark", label: "Benchmark", prompt: "benchmark" },
] as const;

export const EXAMPLES = [
  {
    label: "exit load for HDFC Mid Cap Fund Direct Growth",
    question: "What is the exit load for HDFC Mid Cap Fund Direct Growth?",
  },
  {
    label: "benchmark of HDFC Silver ETF FoF Direct Growth",
    question: "What is the benchmark of HDFC Silver ETF FoF Direct Growth?",
  },
  {
    label: "minimum SIP for HDFC Large Cap Fund Direct Growth",
    question: "What is the minimum SIP for HDFC Large Cap Fund Direct Growth?",
  },
] as const;

export const RELATED_TEMPLATES = [
  { icon: "lock_clock", label: "Exit load", prompt: "exit load" },
  { icon: "speed", label: "Riskometer rating", prompt: "riskometer" },
  { icon: "payments", label: "Minimum SIP amount", prompt: "minimum SIP" },
  { icon: "monitoring", label: "Benchmark index", prompt: "benchmark" },
] as const;

export type SchemeId = (typeof SCHEMES)[number]["id"];
export type FactId = (typeof FACTS)[number]["id"];

export type ChatPayload = {
  answer: string;
  refused: boolean;
  refusal_reason: string | null;
  citation: string | null;
  last_updated: string | null;
};

export function schemeById(id: string | null) {
  return SCHEMES.find((scheme) => scheme.id === id) ?? null;
}

export function detectScheme(text: string, fallback: SchemeId | null) {
  const value = text.toLowerCase();
  if (value.includes("silver")) return "silver-fof" as const;
  if (value.includes("multi")) return "multi-cap" as const;
  if (value.includes("small")) return "small-cap" as const;
  if (value.includes("mid")) return "mid-cap" as const;
  if (value.includes("large")) return "large-cap" as const;
  return fallback;
}

export function buildPrompt(schemeId: SchemeId, factId: FactId) {
  const scheme = schemeById(schemeId);
  const fact = FACTS.find((item) => item.id === factId);
  if (!scheme || !fact) return "";
  return `What is the ${fact.prompt} for ${scheme.queryName}?`;
}

export function stripAnswerNoise(answer: string) {
  return answer
    .replace(/\s*Source:\s*\S+/gi, "")
    .replace(/\s*Last updated from sources:\s*\S+/gi, "")
    .trim();
}

export function refusalTitle(reason: string | null) {
  switch (reason) {
    case "advisory":
      return "Refusal Advisory · No investment advice";
    case "performance":
      return "Refused — no return calculations";
    case "insufficient_evidence":
      return "Insufficient evidence in curated sources";
    case "oos":
      return "Out of scope";
    case "pii":
      return "Personal data not accepted";
    default:
      return "Refused";
  }
}

export function relatedQuestions(schemeId: string | null) {
  const scheme = schemeById(schemeId) ?? schemeById("small-cap");
  if (!scheme) return [];
  return RELATED_TEMPLATES.map((item) => ({
    icon: item.icon,
    label: item.label.includes("Exit") ? `Exit load of ${scheme.short}` : item.label,
    question: `What is the ${item.prompt} for ${scheme.queryName}?`,
  }));
}

export function recoveryChips(question: string) {
  const mentioned = SCHEMES.filter((scheme) => {
    const text = question.toLowerCase();
    return text.includes(scheme.short.toLowerCase().split(" ")[0]) || text.includes(scheme.label.toLowerCase());
  });
  const focus = mentioned.length ? mentioned : SCHEMES.slice(0, 2);
  const chips = [];
  if (focus[0]) {
    chips.push({
      icon: "pie_chart",
      question: `What is the expense ratio for ${focus[0].queryName}?`,
      label: `Expense ratio: ${focus[0].short}`,
    });
  }
  const second = focus[1] || focus[0];
  if (second) {
    chips.push({
      icon: "speed",
      question: `What is the riskometer for ${second.queryName}?`,
      label: `Riskometer for ${second.short}`,
    });
  }
  const exitScheme = focus[0] || SCHEMES[0];
  chips.push({
    icon: "timer",
    question: `What is the exit load for ${exitScheme.queryName}?`,
    label: `Exit load of ${exitScheme.short}`,
  });
  return chips;
}
