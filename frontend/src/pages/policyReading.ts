const labels: Record<string, string> = {
  "purpose and scope": "What this covers",
  "decision criteria": "When this applies",
  "policy and procedure": "What to do",
  "exceptions": "When to pause",
  "approval and evidence": "Who approves and what to record",
};

export function policySections(text: string) {
  const headings = /(?:^|\s)#{1,6}\s+(purpose and scope|decision criteria|policy and procedure|exceptions|approval and evidence)\b/gi;
  const matches = Array.from(text.matchAll(headings));
  return matches.flatMap((match, index) => {
    const name = match[1].toLowerCase();
    const body = text.slice(match.index! + match[0].length, matches[index + 1]?.index).trim();
    // A retrieved excerpt can stop in the middle of its final sentence.
    const complete = body.match(/^[\s\S]*[.!?؟](?=\s|$)/)?.[0];
    return complete ? [{ name, label: labels[name], text: complete }] : [];
  });
}

export function policyTakeaway(text: string, question = "") {
  const sections = policySections(text);
  const preferred = /\b(who|approv\w*|authoriz\w*)\b/i.test(question) ? "approval and evidence"
    : /\b(when|under what)\b/i.test(question) ? "decision criteria" : "policy and procedure";
  return sections.find(section => section.name === preferred) ?? sections[0];
}
