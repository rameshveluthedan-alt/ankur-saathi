/**
 * The score a child is shown (26 Nov): the score, and the level, come from the CORE problems alone. The optional extras she tried are shown beside it, for the teacher's
 * information, and are never part of the score. The server sends extras_attempted / extras_correct with each child (prompts/vision_analysis.py rescore).
 */
import { bi } from './language';

/** "Extras (not in the score): 1 of 2 right", or '' when the child tried no extra. */
export function extrasNote(child) {
  const tried = Number(child && child.extras_attempted) || 0;
  if (tried <= 0) return '';
  const right = Number(child.extras_correct) || 0;
  return bi(`अतिरिक्त सवाल (स्कोर में नहीं): ${tried} में से ${right} सही`, `Extras (not in the score): ${right} of ${tried} right`);
}
