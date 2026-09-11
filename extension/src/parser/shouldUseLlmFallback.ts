/**
 * The one gate between the deterministic parse and the model.
 *
 * Trivial by design, and separate so it stays that way: the deterministic
 * parsers always run first, and the only thing that may open the door to an LLM
 * call is a required field they left empty. Any future condition -- a cooldown,
 * an opt-out, a page too short to be worth sending -- belongs here rather than
 * spread through the caller.
 */
export function shouldUseLlmFallback(missingFields: string[]): boolean {
  return missingFields.length > 0;
}
